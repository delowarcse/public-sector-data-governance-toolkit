"""Declarative data quality rules, run with pandera, and a scored report.

Rules live in a YAML file next to the metadata. Each one names a dimension
(completeness, validity, uniqueness, consistency, timeliness), a check, and
the share of rows that must pass. With `from_metadata: true` the rules also
include what the metadata already declares about each field (required,
type, allowed values, unique), so nothing has to be written twice.

Every rule becomes a pandera check, and pandera runs them all in one pass
(`lazy=True`); the failure cases it returns are mapped back to the rules by
their position in the schema. A rule's score is the share of the rows it
applies to that pass; a dimension's score is the mean of its rules' scores,
and the overall score is the mean of the dimensions that have rules.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

import pandas as pd
import pandera.pandas as pa
import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from govkit import pii, values
from govkit.io import read_table
from govkit.metadata import DatasetMetadata, _friendly, _where
from govkit.metadata import load as load_metadata

DIMENSIONS = ("completeness", "validity", "uniqueness", "consistency", "timeliness")
Dimension = Literal["completeness", "validity", "uniqueness", "consistency", "timeliness"]
CheckKind = Literal[
    "not_null", "unique", "allowed_values", "pattern", "between", "type", "compare",
    "required_if", "empty_if", "determines", "row_sum", "matches_totals", "freshness",
    "not_future",
]  # fmt: skip
OPS = {"<": "lt", "<=": "le", "==": "eq", "!=": "ne", ">=": "ge", ">": "gt"}
NEEDS = {
    "not_null": ["column"], "unique": [], "allowed_values": ["column", "values"],
    "pattern": ["column", "pattern"], "between": ["column"], "type": ["column", "type"],
    "compare": ["left", "op", "right"], "required_if": ["column", "when"],
    "empty_if": ["column", "when"], "determines": ["key", "column"],
    "row_sum": ["columns", "total"], "matches_totals": ["key", "columns", "other"],
    "freshness": ["column", "max_age_days"], "not_future": ["column"],
}  # fmt: skip


class RulesError(ValueError):
    pass


class Condition(BaseModel):
    model_config = ConfigDict(extra="forbid")
    column: str
    equals: str | None = None
    isin: list[str] | None = Field(None, alias="in")
    filled: bool | None = None


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)
    id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
    dimension: Dimension
    check: CheckKind
    description: str = Field(min_length=1)
    column: str | None = None
    columns: list[str] | None = None
    values: list[str] | None = None
    pattern: str | None = None
    min: float | dt.date | None = None
    max: float | dt.date | None = None
    type: str | None = None
    format: str | None = None
    left: str | None = None
    op: Literal["<", "<=", "==", "!=", ">=", ">"] | None = None
    right: str | None = None
    when: Condition | None = None
    key: str | None = None
    total: str | None = None
    other: str | None = None
    other_key: str | None = None
    max_age_days: int | None = None
    threshold: float = Field(1.0, ge=0, le=1)
    severity: Literal["error", "warning"] = "error"
    source: str = "rules file"

    @model_validator(mode="after")
    def _has_what_it_needs(self):
        missing = [k for k in NEEDS[self.check] if getattr(self, k) is None]
        if self.check == "unique" and not (self.column or self.columns):
            missing.append("column or columns")
        if self.check == "between" and self.min is None and self.max is None:
            missing.append("min or max")
        if missing:
            raise ValueError(f"a {self.check} rule needs {', '.join(missing)}")
        if self.pattern:
            try:
                re.compile(self.pattern)
            except re.error as exc:
                raise ValueError(f"pattern is not a valid regular expression: {exc}") from None
        return self


class RuleFile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    from_metadata: bool = True
    as_of: dt.date | None = None
    rules: list[Rule] = Field(default_factory=list)


def load_rules(path: str | Path) -> RuleFile:
    path = Path(path)
    if not path.exists():
        raise RulesError(f"{path}: file not found")
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise RulesError(f"{path} is not valid YAML: {exc}") from None
    try:
        rf = RuleFile.model_validate(raw)
    except ValidationError as exc:
        lines = [f"  {_where(e['loc'], raw)}: {_friendly(e)}" for e in exc.errors()]
        raise RulesError(f"{path} has rules that cannot be run:\n" + "\n".join(lines)) from None
    ids = [r.id for r in rf.rules]
    twice = sorted({i for i in ids if ids.count(i) > 1})
    if twice:
        raise RulesError(f"{path}: rule ids used twice: {', '.join(twice)}")
    return rf


def rules_from_metadata(md: DatasetMetadata) -> list[Rule]:
    """The rules a metadata file implies: required, typed, allowed and unique fields."""
    out = []
    for f in md.fields:
        slug = re.sub(r"[^A-Za-z0-9_.-]+", "_", f.name)
        if f.required:
            out.append(Rule(id=f"{slug}.filled", dimension="completeness", check="not_null",
                            column=f.name, description=f"{f.name} is filled in.",
                            source="metadata"))  # fmt: skip
        if f.type in ("integer", "number", "boolean", "date"):
            fmt = f" ({f.format})" if f.format else ""
            out.append(Rule(id=f"{slug}.type", dimension="validity", check="type", column=f.name,
                            type=f.type, format=f.format, source="metadata",
                            description=f"{f.name} holds {f.type} values{fmt}."))  # fmt: skip
        if f.allowed_values is not None:
            out.append(Rule(id=f"{slug}.allowed", dimension="validity", check="allowed_values",
                            column=f.name, values=f.allowed_values, source="metadata",
                            description=f"{f.name} is one of the allowed values."))  # fmt: skip
        if f.unique:
            out.append(Rule(id=f"{slug}.unique", dimension="uniqueness", check="unique",
                            column=f.name, description=f"No two rows share a {f.name}.",
                            source="metadata"))  # fmt: skip
    return out


# --------------------------------------------------------------------------
# Compiling rules into pandera checks
# --------------------------------------------------------------------------


def data_path(
    md_path: Path, md: DatasetMetadata, data_paths: dict[str, Path] | None = None
) -> Path:
    """Where a dataset's data is: its distribution.path, unless a run points elsewhere."""
    if data_paths and md.id in data_paths:
        return Path(data_paths[md.id])
    if not md.distribution.path:
        raise RulesError(f"{md_path} has no distribution.path, so there is no data to read")
    return md_path.parent / md.distribution.path


@dataclass
class Context:
    df: pd.DataFrame
    md: DatasetMetadata | None
    as_of: dt.date
    base: Path
    data_paths: dict[str, Path] = field(default_factory=dict)
    others: dict = field(default_factory=dict)

    def other_table(self, rel: str) -> pd.DataFrame:
        """Another dataset named by its metadata file, read once."""
        if rel not in self.others:
            md_path = (self.base / rel).resolve()
            md = load_metadata(md_path)
            self.others[rel] = read_table(data_path(md_path, md, self.data_paths),
                                          sheet=md.distribution.sheet,
                                          table=md.distribution.table).frame  # fmt: skip
        return self.others[rel]

    def filled(self, col: str) -> pd.Series:
        """True where the column has a value; the metadata's placeholders count as empty."""
        spec = self.md.field(col) if self.md else None
        s = self.df[col]
        ok = s.notna() & (s.astype(str).str.strip() != "")
        if spec and spec.missing_values:
            ok &= ~s.isin(spec.missing_values)
        return ok.fillna(False).astype(bool)

    def text(self, col: str) -> pd.Series:
        return self.df[col].astype(str).where(self.filled(col))

    def date_format(self, col: str, given: str | None) -> str | None:
        if given:
            return given
        spec = self.md.field(col) if self.md else None
        return spec.format if spec else None

    def is_date(self, col: str) -> bool:
        spec = self.md.field(col) if self.md else None
        return bool(spec and spec.type == "date")

    def comparable(self, col: str):
        """Dates if the metadata says so or the values look like dates, else numbers."""
        if self.is_date(col):
            return self.number_or_date(col, as_date=True)
        s = self.text(col)
        numbers = pd.to_numeric(s, errors="coerce")
        dates = values.parse_dates(s)
        return dates if dates.notna().sum() > numbers.notna().sum() else numbers

    def number_or_date(self, col: str, fmt: str | None = None, as_date: bool | None = None):
        s = self.text(col)
        if as_date if as_date is not None else self.is_date(col):
            return values.parse_dates(s, self.date_format(col, fmt))
        return pd.to_numeric(s, errors="coerce")


def _bound(value, as_date: bool):
    if value is None:
        return None
    if as_date:
        return pd.Timestamp(value)
    return float(value) if not isinstance(value, dt.date) else pd.Timestamp(value)


def _condition(ctx: Context, c: Condition) -> pd.Series:
    if c.column not in ctx.df.columns:
        raise RulesError(f"the condition's column {c.column!r} is not in the data")
    s = ctx.text(c.column)
    if c.filled is not None:
        return ctx.filled(c.column) if c.filled else ~ctx.filled(c.column)
    if c.equals is not None:
        return (s == c.equals).fillna(False).astype(bool)
    if c.isin is not None:
        return s.isin(c.isin).fillna(False).astype(bool)
    raise RulesError(f"a condition on {c.column!r} needs equals, in, or filled")


def problem(rule: Rule, ctx: Context) -> str | None:
    """Why a rule cannot run on this data, if it cannot."""
    needed = [c for c in (rule.column, rule.left, rule.right, rule.key, rule.total) if c]
    needed += rule.columns or []
    if rule.when:
        needed.append(rule.when.column)
    for col in needed:
        if col not in ctx.df.columns:
            return f"column {col!r} is not in the data"
    if rule.check == "matches_totals":
        try:
            other = ctx.other_table(rule.other)
        except (RulesError, ValueError) as exc:
            return str(exc).splitlines()[0]
        for col in [rule.other_key or rule.key, *rule.columns]:
            if col not in other.columns:
                return f"column {col!r} is not in {rule.other}'s data"
    return None


def evaluate_rule(rule: Rule, ctx: Context) -> tuple[pd.Series, pd.Series]:
    """(applies, passes): which rows the rule applies to, and which of those pass.

    Dataset-level rules (freshness) return one-row series.
    """
    df = ctx.df
    every = pd.Series(True, index=df.index)
    k = rule.check
    if k == "not_null":
        return every, ctx.filled(rule.column)
    if k == "unique":
        cols = rule.columns or [rule.column]
        applies = pd.concat([ctx.filled(c) for c in cols], axis=1).all(axis=1)
        dup = df.loc[applies, cols].astype(str).duplicated(keep=False)
        return applies, ~dup.reindex(df.index, fill_value=False)
    if k in ("allowed_values", "pattern", "type"):
        applies = ctx.filled(rule.column)
        s = df[rule.column].astype(str)
        if k == "allowed_values":
            ok = s.isin(rule.values)
        elif k == "pattern":
            ok = s.str.fullmatch(rule.pattern).fillna(False)
        else:
            ok = pd.Series(False, index=df.index)
            fmt = ctx.date_format(rule.column, rule.format)
            ok[applies] = values.conforms(s[applies], rule.type, fmt)
        return applies, ok.astype(bool) | ~applies
    if k == "between":
        as_date = (
            isinstance(rule.min, dt.date)
            or isinstance(rule.max, dt.date)
            or ctx.is_date(rule.column)
        )
        v = ctx.number_or_date(rule.column, rule.format, as_date)
        # Values that are not numbers or dates at all are the type rule's to judge.
        applies = ctx.filled(rule.column) & v.notna()
        lo, hi = _bound(rule.min, as_date), _bound(rule.max, as_date)
        ok = v.notna()
        if lo is not None:
            ok &= v >= lo
        if hi is not None:
            ok &= v <= hi
        return applies, ok.fillna(False).astype(bool) | ~applies
    if k == "not_future":
        v = ctx.number_or_date(rule.column, rule.format, True)
        applies = ctx.filled(rule.column) & v.notna()
        ok = (v <= pd.Timestamp(ctx.as_of)).fillna(False)
        return applies, ok.astype(bool) | ~applies
    if k == "compare":
        a, b = ctx.comparable(rule.left), ctx.comparable(rule.right)
        if pd.api.types.is_datetime64_any_dtype(a) != pd.api.types.is_datetime64_any_dtype(b):
            raise RulesError(f"rule {rule.id}: {rule.left} and {rule.right} are not both dates")
        applies = (a.notna() & b.notna()).astype(bool)
        ok = getattr(a, OPS[rule.op])(b).fillna(False).astype(bool)
        return applies, ok | ~applies
    if k == "required_if":
        applies = _condition(ctx, rule.when)
        return applies, ctx.filled(rule.column) | ~applies
    if k == "empty_if":
        applies = _condition(ctx, rule.when)
        return applies, ~ctx.filled(rule.column) | ~applies
    if k == "determines":
        applies = ctx.filled(rule.key)
        sub = df.loc[applies, [rule.key, rule.column]].astype(str)
        counts = sub.groupby(rule.key)[rule.column].transform("nunique")
        return applies, (counts == 1).reindex(df.index, fill_value=True)
    if k == "row_sum":
        parts = pd.concat([pd.to_numeric(ctx.text(c), errors="coerce") for c in rule.columns],
                          axis=1)  # fmt: skip
        total = pd.to_numeric(ctx.text(rule.total), errors="coerce")
        applies = parts.notna().all(axis=1) & total.notna()
        ok = (parts.sum(axis=1) - total).abs() < 1e-9
        return applies.astype(bool), ok.astype(bool) | ~applies
    if k == "matches_totals":
        return _matches_totals(rule, ctx)
    if k == "freshness":
        v = ctx.number_or_date(rule.column, rule.format, True)
        newest = v.max()
        ok = pd.notna(newest) and (pd.Timestamp(ctx.as_of) - newest).days <= rule.max_age_days
        return pd.Series([True]), pd.Series([bool(ok)])
    raise RulesError(f"rule {rule.id}: unknown check {k}")  # pragma: no cover


def _matches_totals(rule: Rule, ctx: Context) -> tuple[pd.Series, pd.Series]:
    other = ctx.other_table(rule.other)
    other_key = rule.other_key or rule.key
    df = ctx.df
    mine = df[[rule.key, *rule.columns]].copy()
    mine[rule.columns] = mine[rule.columns].apply(pd.to_numeric, errors="coerce")
    sums = mine.groupby(rule.key)[rule.columns].sum()
    theirs = other[[other_key, *rule.columns]].copy()
    theirs[rule.columns] = theirs[rule.columns].apply(pd.to_numeric, errors="coerce")
    theirs = theirs.groupby(other_key)[rule.columns].sum()
    theirs.index.name = rule.key
    joined = sums.join(theirs, how="left", rsuffix="__other")
    other_cols = [f"{c}__other" for c in rule.columns]
    match = (joined[rule.columns].to_numpy() == joined[other_cols].to_numpy()).all(axis=1)
    good_keys = set(joined.index[match])
    applies = ctx.filled(rule.key)
    ok = df[rule.key].isin(good_keys)
    return applies, ok.astype(bool) | ~applies


@dataclass
class RuleResult:
    id: str
    dimension: str
    check: str
    description: str
    source: str
    severity: str
    threshold: float
    applies: int
    failed: int
    score: float
    passed: bool
    failing_rows: list[int] = field(default_factory=list)
    examples: list[str] = field(default_factory=list)
    error: str = ""
    columns: list[str] = field(default_factory=list)


@dataclass
class QualityReport:
    dataset: str
    title: str
    rows: int
    as_of: dt.date
    rules: list[RuleResult]
    dimensions: dict[str, float]
    score: float | None

    @property
    def failed(self) -> list[RuleResult]:
        return [r for r in self.rules if not r.passed]


def _schema(rules: list[Rule], ctx: Context):
    """One pandera schema holding every rule as a dataframe-level check.

    pandera calls each check during validation; the check records which rows
    the rule applies to (for the score) and returns which rows pass.
    """
    applies: dict[int, pd.Series] = {}
    errors: dict[int, str] = {}
    checks = []
    for i, rule in enumerate(rules):

        def check(_frame, i=i, rule=rule):
            try:
                applies[i], passes = evaluate_rule(rule, ctx)
            except Exception as exc:  # a rule that breaks is reported, not fatal
                errors[i] = f"{type(exc).__name__}: {exc}"
                applies[i] = pd.Series(False, index=ctx.df.index)
                return pd.Series(True, index=ctx.df.index)
            return passes

        checks.append(pa.Check(check, name=rule.id, ignore_na=False, error=rule.description))
    return pa.DataFrameSchema(checks=checks), applies, errors


def _columns(rule: Rule) -> list[str]:
    cols = [c for c in (rule.column, rule.left, rule.right, rule.key, rule.total) if c]
    return list(dict.fromkeys(cols + (rule.columns or [])))


def _examples(rows: list[int], rule: Rule, ctx: Context) -> list[str]:
    cols = [c for c in (rule.column, rule.left, rule.right, rule.key) if c] or (rule.columns or [])
    out = []
    for r in rows[:3]:
        parts = []
        for col in cols[:3]:
            spec = ctx.md.field(col) if ctx.md else None
            v = ctx.df.at[ctx.df.index[r], col]
            v = "(empty)" if pd.isna(v) else str(v)
            if spec and spec.personal_information not in (None, "none") and v != "(empty)":
                v = pii.mask(v, spec.personal_information)
            parts.append(f"{col}={v}")
        out.append("row " + str(r + 1) + ": " + ", ".join(parts))
    return out


def run(
    df: pd.DataFrame,
    rules: list[Rule],
    md: DatasetMetadata | None = None,
    as_of: dt.date | None = None,
    base: str | Path = ".",
    label: str = "",
    data_paths: dict[str, Path] | None = None,
) -> QualityReport:
    as_of = as_of or (md.modified if md else dt.date.today())
    ctx = Context(df.reset_index(drop=True), md, as_of, Path(base), dict(data_paths or {}))
    usable, broken = [], []
    for rule in rules:
        why = problem(rule, ctx)
        if why:
            broken.append((rule, why))
        else:
            usable.append(rule)
    schema, applied, run_errors = _schema(usable, ctx)
    failing: dict[int, set[int]] = {i: set() for i in range(len(usable))}
    try:
        schema.validate(ctx.df, lazy=True)
    except pa.errors.SchemaErrors as exc:
        fc = exc.failure_cases
        for num, idx in zip(fc["check_number"], fc["index"], strict=True):
            if pd.notna(idx):
                failing[int(num)].add(int(idx))
            else:
                failing[int(num)].add(0)  # a dataset-level rule failed
    results: list[RuleResult] = []
    for i, rule in enumerate(usable):
        if i in run_errors:
            broken.append((rule, run_errors[i]))
            continue
        applies = applied[i]
        n = int(applies.sum())
        rows = sorted(failing[i])
        score = (n - len(rows)) / n if n else 1.0
        dataset_level = len(applies) == 1 and rule.check == "freshness"
        results.append(RuleResult(
            rule.id, rule.dimension, rule.check, rule.description, rule.source, rule.severity,
            rule.threshold, n, len(rows), round(score, 4), score >= rule.threshold,
            [] if dataset_level else rows[:50],
            [] if dataset_level else _examples(rows, rule, ctx),
        ))  # fmt: skip
    for rule, err in broken:
        results.append(RuleResult(rule.id, rule.dimension, rule.check, rule.description,
                                  rule.source, rule.severity, rule.threshold, 0, 0, 0.0, False,
                                  error=err))  # fmt: skip
    by_id = {r.id: r for r in rules}
    for res in results:
        res.columns = _columns(by_id[res.id])
    dims = {}
    for d in DIMENSIONS:
        scores = [r.score for r in results if r.dimension == d]
        if scores:
            dims[d] = round(100 * sum(scores) / len(scores), 2)
    overall = round(sum(dims.values()) / len(dims), 2) if dims else None
    return QualityReport(md.id if md else label, md.title if md else label, len(df), as_of,
                         results, dims, overall)  # fmt: skip


def run_for_metadata(
    md_path: str | Path,
    rules_path: str | Path | None = None,
    as_of: dt.date | None = None,
    data_paths: dict[str, Path] | None = None,
    frame: pd.DataFrame | None = None,
) -> QualityReport:
    """Run a dataset's rules: the rules file its metadata names (or the one given).

    `data_paths` maps dataset ids to other copies of their data, so the same
    metadata and rules can check the full files as well as the samples.
    `frame` is the data, when the caller has already read it.
    """
    md_path = Path(md_path)
    md = load_metadata(md_path)
    rules_path = Path(rules_path) if rules_path else (
        md_path.parent / md.quality_rules if md.quality_rules else None
    )  # fmt: skip
    rf = load_rules(rules_path) if rules_path else RuleFile()
    rules = (rules_from_metadata(md) if rf.from_metadata else []) + rf.rules
    if frame is None:
        frame = read_table(data_path(md_path, md, data_paths), sheet=md.distribution.sheet,
                           table=md.distribution.table).frame  # fmt: skip
    base = rules_path.parent if rules_path else md_path.parent
    return run(frame, rules, md, as_of or rf.as_of, base, data_paths=data_paths)


# --------------------------------------------------------------------------
# Reports
# --------------------------------------------------------------------------


def to_dict(q: QualityReport) -> dict:
    return {
        "dataset": q.dataset,
        "title": q.title,
        "rows": q.rows,
        "as_of": q.as_of.isoformat(),
        "score": q.score,
        "dimensions": q.dimensions,
        "rules_total": len(q.rules),
        "rules_failed": len(q.failed),
        "row_numbers": "count from 1: row 1 is the first row after the header",
        "rules": [_rule_dict(r) for r in q.rules],
    }


def _rule_dict(r: RuleResult) -> dict:
    d = asdict(r)
    # Reports count rows as people do, from 1, matching the examples; code uses positions.
    d["failing_rows"] = [i + 1 for i in r.failing_rows]
    return d


def markdown(q: QualityReport) -> str:
    lines = [
        f"# Data quality: {q.title}",
        "",
        f"**Overall score: {q.score if q.score is not None else 'no rules'}** out of 100, "
        f"from {len(q.rules)} rules on {q.rows:,} rows (as of {q.as_of}). "
        f"{len(q.failed)} rules fall short of their threshold.",
        "",
        "| Dimension | Score | Rules |",
        "|---|---|---|",
    ]
    for d, s in q.dimensions.items():
        n = sum(r.dimension == d for r in q.rules)
        lines.append(f"| {d} | {s} | {n} |")
    lines += ["", "## Rules", "",
              "| Rule | Dimension | What it checks | Rows checked | Failed | Score | Result |",
              "|---|---|---|---|---|---|---|"]  # fmt: skip
    for r in sorted(q.rules, key=lambda r: (r.passed, DIMENSIONS.index(r.dimension), r.id)):
        result = (
            "pass"
            if r.passed
            else ("could not run" if r.error else ("warn" if r.severity == "warning" else "fail"))
        )
        lines.append(f"| {r.id} | {r.dimension} | {r.description} | {r.applies:,} | "
                     f"{r.failed:,} | {r.score * 100:.1f}% | {result} |")  # fmt: skip
    failed = [r for r in q.rules if r.failed or r.error]
    if failed:
        lines += ["", "## What failed", ""]
        for r in failed:
            if r.error:
                lines.append(f"- **{r.id}** could not run: {r.error}")
                continue
            ex = "; ".join(r.examples) if r.examples else "the dataset as a whole"
            lines.append(f"- **{r.id}** ({r.failed:,} rows): {ex}")
    lines += ["", "Scores: a rule's score is the share of the rows it applies to that pass; a "
              "dimension's is the mean of its rules; the overall score is the mean of the "
              "dimensions. A rule passes when its score reaches its threshold (100% unless the "
              "rules file says otherwise). Masked values hide personal information."]  # fmt: skip
    return "\n".join(lines) + "\n"


HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Data quality: {{ q.title }}</title>
<style>
body{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;margin:2rem auto;max-width:72rem;
padding:0 1rem;color:#1f2328;line-height:1.45}
table{border-collapse:collapse;width:100%;margin:1rem 0}
th,td{border-bottom:1px solid #d0d7de;padding:.4rem .5rem;text-align:left;vertical-align:top}
th{background:#f6f8fa}.num{text-align:right;font-variant-numeric:tabular-nums}
.pass{color:#1a7f37}.fail{color:#cf222e;font-weight:600}.score{font-size:2rem;font-weight:700}
small{color:#59636e}
</style></head><body>
<h1>Data quality: {{ q.title }}</h1>
<p><span class="score">{{ q.score }}</span> / 100 overall, from {{ q.rules|length }} rules on
{{ "{:,}".format(q.rows) }} rows, as of {{ q.as_of }}. {{ q.failed|length }} rules fall short.</p>
<table><thead><tr><th>Dimension</th><th class="num">Score</th></tr></thead><tbody>
{% for d, s in q.dimensions.items() %}<tr><td>{{ d }}</td><td class="num">{{ s }}</td></tr>
{% endfor %}</tbody></table>
<table><thead><tr><th>Rule</th><th>Dimension</th><th>What it checks</th><th class="num">Rows</th>
<th class="num">Failed</th><th class="num">Score</th><th>Result</th></tr></thead><tbody>
{% for r in rules %}<tr><td>{{ r.id }}</td><td>{{ r.dimension }}</td><td>{{ r.description }}
{% if r.examples %}<br><small>{{ r.examples|join("; ") }}</small>{% endif %}
{% if r.error %}<br><small>{{ r.error }}</small>{% endif %}</td>
<td class="num">{{ "{:,}".format(r.applies) }}</td>
<td class="num">{{ "{:,}".format(r.failed) }}</td>
<td class="num">{{ "%.1f"|format(r.score * 100) }}%</td>
{% set res = 'pass' if r.passed else ('could not run' if r.error
   else ('warn' if r.severity == 'warning' else 'fail')) %}
<td class="{{ 'pass' if r.passed else 'fail' }}">{{ res }}</td></tr>
{% endfor %}</tbody></table>
<p><small>A rule's score is the share of the rows it applies to that pass; a dimension's score is
the mean of its rules; the overall score is the mean of the dimensions.</small></p>
</body></html>
"""


def html(q: QualityReport) -> str:
    from jinja2 import Environment

    env = Environment(autoescape=True)
    rules = sorted(q.rules, key=lambda r: (r.passed, DIMENSIONS.index(r.dimension), r.id))
    return env.from_string(HTML).render(q=q, rules=rules)


def write_report(q: QualityReport, out_dir: str | Path) -> list[Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = re.sub(r"[^A-Za-z0-9_.-]+", "_", q.dataset or "table")
    j = out_dir / f"{stem}.quality.json"
    j.write_text(json.dumps(to_dict(q), indent=2) + "\n", encoding="utf-8", newline="\n")
    m = out_dir / f"{stem}.quality.md"
    m.write_text(markdown(q), encoding="utf-8", newline="\n")
    h = out_dir / f"{stem}.quality.html"
    h.write_text(html(q), encoding="utf-8", newline="\n")
    return [j, m, h]
