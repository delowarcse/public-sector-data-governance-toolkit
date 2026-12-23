"""De-identification: a written plan applied to a table, with a k-anonymity check.

A plan (YAML) says what happens to each field before the data leaves the
program: keep it, drop it, replace it with a keyed pseudonym, generalize it
(a date to its month or year, a postal code to its first three characters, a
number to a band), mask it, or redact the personal information inside free
text. It also names the quasi-identifiers, the fields an outsider could
match against other sources, and the k the release must meet.

After applying the plan, `apply` checks k-anonymity on the quasi-identifiers:
every combination of their values must be shared by at least k records. If
too many records sit in smaller groups, it generalizes further, one step at a
time, always the quasi-identifier with the most distinct values (the greedy
search of Sweeney's Datafly), until the records left in small groups are few
enough to suppress (at most `max_suppression` of them). The output is then
scanned again for personal information.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

import pandas as pd
import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from govkit import pii, values
from govkit.metadata import DatasetMetadata, _friendly, _where

Action = Literal["keep", "drop", "pseudonymize", "generalize", "mask", "redact"]
DATE_LEVELS = ["day", "month", "year", "5 years", "10 years", "suppressed"]
POSTAL_LEVELS = ["full", "3 characters", "2 characters", "1 character", "suppressed"]
NUMBER_LEVELS = ["exact", "band of 5", "band of 10", "band of 20", "suppressed"]
OTHER_LEVELS = ["exact", "suppressed"]
GENERALIZE_TO = {
    "month": ("date", 1), "year": ("date", 2), "5 years": ("date", 3), "10 years": ("date", 4),
    "fsa": ("postal", 1), "3 characters": ("postal", 1), "2 characters": ("postal", 2),
    "1 character": ("postal", 3), "band of 5": ("number", 1), "band of 10": ("number", 2),
    "band of 20": ("number", 3),
}  # fmt: skip


class DeidError(ValueError):
    pass


class FieldPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Action
    to: str | None = None
    rename: str | None = None

    @field_validator("to")
    @classmethod
    def _known(cls, v):
        if v is not None and v not in GENERALIZE_TO:
            raise ValueError(f"generalize to one of: {', '.join(GENERALIZE_TO)}")
        return v


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    purpose: str = Field(min_length=1, description="Who gets the de-identified data, and why.")
    key_file: str | None = Field(None, description="The secret key for pseudonyms.")
    quasi_identifiers: list[str] = Field(default_factory=list)
    sensitive: list[str] = Field(default_factory=list)
    k: int = Field(5, ge=2)
    max_suppression: float = Field(0.05, ge=0, le=1)
    default: Literal["keep", "drop"] | None = None
    fields: dict[str, FieldPlan]

    @field_validator("fields", mode="before")
    @classmethod
    def _short_forms(cls, v):
        # "drop" and {generalize: year, rename: birth_year} both read naturally in YAML.
        out = {}
        for name, item in (v or {}).items():
            if isinstance(item, str):
                item = {"action": item}
            elif isinstance(item, dict) and "action" not in item:
                verbs = [a for a in ("generalize", "mask", "redact", "keep", "drop",
                                     "pseudonymize") if a in item]  # fmt: skip
                if len(verbs) == 1:
                    item = dict(item)
                    to = item.pop(verbs[0])
                    item["action"] = verbs[0]
                    if verbs[0] == "generalize":
                        item["to"] = to
            out[str(name)] = item
        return out


def load_plan(path: str | Path) -> Plan:
    path = Path(path)
    if not path.exists():
        raise DeidError(f"{path}: file not found")
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise DeidError(f"{path} is not valid YAML: {exc}") from None
    try:
        return Plan.model_validate(raw)
    except ValidationError as exc:
        lines = [f"  {_where(e['loc'])}: {_friendly(e)}" for e in exc.errors()]
        raise DeidError(f"{path} is not a de-identification plan govkit can apply:\n"
                        + "\n".join(lines)) from None  # fmt: skip


def make_key(path: str | Path) -> Path:
    path = Path(path)
    if path.exists():
        raise DeidError(f"{path} exists; a new key would change every pseudonym")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(secrets.token_hex(32) + "\n", encoding="ascii")
    return path


def _key(plan: Plan, base: Path) -> bytes:
    if not plan.key_file:
        raise DeidError("pseudonymize needs key_file in the plan: a secret kept outside the "
                        "data and out of version control")  # fmt: skip
    path = base / plan.key_file
    if not path.exists():
        raise DeidError(f"the key file {path} does not exist: create one with "
                        f"`govkit keygen {path}` and keep it out of version control")  # fmt: skip
    key = path.read_bytes().strip()
    if len(key) < 32:
        raise DeidError(f"the key in {path} is too short to keep pseudonyms safe (32+ bytes)")
    return key


def pseudonym(value: str, key: bytes) -> str:
    """The same value always gets the same pseudonym; without the key it cannot be reversed."""
    return "P-" + hmac.new(key, value.encode("utf-8"), hashlib.sha256).hexdigest()[:12]


def _kind(name: str, s: pd.Series, md: DatasetMetadata | None) -> str:
    spec = md.field(name) if md else None
    if (spec and spec.personal_information == "POSTAL_CODE") or pii.header_type(name) == (
        "POSTAL_CODE"
    ):
        return "postal"
    if (spec and spec.type == "date") or values.infer_type(s) == "date":
        return "date"
    if (spec and spec.type in ("integer", "number")) or values.infer_type(s) in (
        "integer",
        "number",
    ):
        return "number"
    return "other"


def levels_for(kind: str) -> list[str]:
    return {"date": DATE_LEVELS, "postal": POSTAL_LEVELS, "number": NUMBER_LEVELS}.get(
        kind, OTHER_LEVELS
    )


def generalize(s: pd.Series, kind: str, level: int, fmt: str | None = None) -> pd.Series:
    """Values one or more steps up their hierarchy; level 0 leaves them as they are."""
    names = levels_for(kind)
    if level <= 0:
        return s
    if names[min(level, len(names) - 1)] == "suppressed":
        return s.where(s.isna(), "*")
    if kind == "date":
        d = values.parse_dates(s, fmt)
        if level == 1:
            out = d.dt.strftime("%Y-%m")
        elif level == 2:
            out = d.dt.year.astype("Int64").astype(str)
        else:
            width = 5 if level == 3 else 10
            start = (d.dt.year // width) * width
            out = (
                start.astype("Int64").astype(str)
                + "-"
                + (start + width - 1).astype("Int64").astype(str)
            )
        return out.where(d.notna(), s.where(s.isna(), "*"))
    if kind == "postal":
        keep = {1: 3, 2: 2, 3: 1}[level]
        return s.str.replace(" ", "", regex=False).str[:keep].str.upper()
    if kind == "number":
        width = {1: 5, 2: 10, 3: 20}[level]
        n = pd.to_numeric(s, errors="coerce")
        lo = (n // width) * width
        out = lo.astype("Int64").astype(str) + "-" + (lo + width - 1).astype("Int64").astype(str)
        return out.where(n.notna(), s.where(s.isna(), "*"))
    return s.where(s.isna(), "*")


def redact(text: str) -> str:
    """Free text with each piece of personal information the scanner finds replaced."""
    out = text
    for m in sorted(pii.find_in_text(text), key=lambda m: m.start, reverse=True):
        out = out[: m.start] + f"[{m.pii_type}]" + out[m.end :]
    return out


@dataclass
class KAnonymity:
    k: int
    quasi_identifiers: list[str]
    levels: dict[str, str]
    steps: list[str]
    classes: int
    smallest_class: int
    average_class: float
    suppressed_rows: int
    suppressed_share: float
    achieved: bool
    precision: float  # 1 - mean generalization height, Sweeney's Prec


@dataclass
class Diversity:
    field: str
    smallest_l: int
    rows_in_uniform_classes: int


@dataclass
class DeidResult:
    dataset: str
    purpose: str
    rows_in: int
    rows_out: int
    actions: list[dict]
    kanon: KAnonymity | None
    diversity: list[Diversity] = field(default_factory=list)
    rescan: dict = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


def group_keys(df: pd.DataFrame, columns: list[str]) -> pd.Series:
    """One text key per row from the given columns, for counting rows that share values."""
    # A missing value is a value of its own: those records still form groups. Joining
    # whole columns at once is far faster than joining row by row.
    parts = [df[c].astype(object).where(df[c].notna(), "(missing)").astype(str) for c in columns]
    key = parts[0]
    for part in parts[1:]:
        key = key + "\x1f" + part
    return key


def _classes(df: pd.DataFrame, qis: list[str]) -> pd.Series:
    """For each row, how many rows share its quasi-identifier values."""
    keys = group_keys(df, qis)
    return keys.map(keys.value_counts())


def apply(
    df: pd.DataFrame,
    plan: Plan,
    md: DatasetMetadata | None = None,
    base: str | Path = ".",
    label: str = "",
    key: bytes | None = None,
) -> tuple[pd.DataFrame, DeidResult]:
    """Apply a plan. `key` overrides the plan's key file, for keys held only in memory."""
    base = Path(base)
    missing = [c for c in plan.fields if c not in df.columns]
    if missing:
        raise DeidError(f"the plan names fields that are not in the data: {', '.join(missing)}")
    unplanned = [c for c in df.columns if c not in plan.fields]
    if unplanned and plan.default is None:
        raise DeidError("the plan says nothing about: " + ", ".join(unplanned)
                        + ". Give each an action, or set default: drop")  # fmt: skip
    for q in plan.quasi_identifiers + plan.sensitive:
        if q not in df.columns:
            raise DeidError(f"{q} is listed as a quasi-identifier or sensitive field but is not "
                            "in the data")  # fmt: skip
        fp = plan.fields.get(q)
        action = fp.action if fp else plan.default
        # The k-anonymity search re-generalizes quasi-identifiers from the original values,
        # which only makes sense for fields that are kept or generalized.
        if action not in ("keep", "generalize"):
            raise DeidError(f"{q} is listed as a quasi-identifier or sensitive field, so the "
                            f"plan must keep or generalize it, not {action}")  # fmt: skip
    work = df.reset_index(drop=True).copy()
    out = pd.DataFrame(index=work.index)
    actions, kinds, start = [], {}, {}
    used_key = False
    for col in work.columns:
        fp = plan.fields.get(col) or FieldPlan(action=plan.default)
        spec = md.field(col) if md else None
        s = work[col]
        name = fp.rename or col
        detail = ""
        if fp.action == "drop":
            actions.append({"field": col, "action": "drop", "output": "", "detail": ""})
            continue
        if fp.action == "keep":
            out[name] = s
        elif fp.action == "pseudonymize":
            key = key or _key(plan, base)
            used_key = True
            out[name] = s.map(lambda v, key=key: pseudonym(str(v), key), na_action="ignore")
            detail = "keyed HMAC-SHA256"
        elif fp.action == "mask":
            pi_type = spec.personal_information if spec else pii.header_type(col)
            out[name] = s.map(lambda v, t=pi_type: pii.mask(str(v), t), na_action="ignore")
        elif fp.action == "redact":
            # Notes repeat, so each distinct text is scanned once.
            out[name] = s.map({v: redact(str(v)) for v in s.dropna().unique()})
            detail = "personal information the scanner finds is replaced by its type"
        elif fp.action == "generalize":
            kind, level = GENERALIZE_TO[fp.to] if fp.to else (_kind(col, s, md), 1)
            if fp.to and kind != _kind(col, s, md) and kind != "number":
                raise DeidError(f"{col} cannot be generalized to {fp.to!r}: it does not hold "
                                f"{'dates' if kind == 'date' else 'postal codes'}")  # fmt: skip
            out[name] = generalize(s, kind, level, spec.format if spec else None)
            kinds[col], start[col] = kind, level
            detail = f"to {levels_for(kind)[level]}"
        if col in plan.quasi_identifiers and col not in kinds:
            kinds[col], start[col] = _kind(col, s, md), 0
        actions.append({"field": col, "action": fp.action, "output": name, "detail": detail})

    renamed = {c: (plan.fields[c].rename or c) if c in plan.fields else c for c in work.columns}
    qis = [renamed[q] for q in plan.quasi_identifiers]
    kanon = None
    if qis:
        levels = {q: start[q] for q in plan.quasi_identifiers}
        steps = []
        while True:
            for q in plan.quasi_identifiers:
                spec = md.field(q) if md else None
                out[renamed[q]] = generalize(work[q], kinds[q], levels[q],
                                             spec.format if spec else None)  # fmt: skip
            sizes = _classes(out, qis)
            small = sizes < plan.k
            if small.mean() <= plan.max_suppression:
                break
            open_ = [q for q in plan.quasi_identifiers
                     if levels[q] < len(levels_for(kinds[q])) - 1]  # fmt: skip
            if not open_:
                break
            pick = max(open_, key=lambda q: out[renamed[q]].nunique())
            levels[pick] += 1
            steps.append(f"{pick} to {levels_for(kinds[pick])[levels[pick]]}")
        achieved = bool(small.mean() <= plan.max_suppression)
        dropped = int(small.sum()) if achieved else 0
        if achieved:
            out = out[~small].reset_index(drop=True)
        counts = group_keys(out, qis).value_counts() if len(out) else pd.Series(dtype=int)
        heights = [levels[q] / (len(levels_for(kinds[q])) - 1) for q in plan.quasi_identifiers]
        kanon = KAnonymity(
            k=plan.k,
            quasi_identifiers=qis,
            levels={renamed[q]: levels_for(kinds[q])[levels[q]] for q in levels},
            steps=steps,
            classes=int(len(counts)),
            smallest_class=int(counts.min()) if len(counts) else 0,
            average_class=round(float(counts.mean()), 2) if len(counts) else 0.0,
            suppressed_rows=dropped,
            suppressed_share=round(dropped / len(work), 4) if len(work) else 0.0,
            achieved=achieved and (not len(counts) or int(counts.min()) >= plan.k),
            precision=round(1 - sum(heights) / len(heights), 4),
        )

    diversity = []
    if qis and len(out):
        for f in plan.sensitive:
            name = renamed[f]
            keys = group_keys(out, qis)
            l_per_row = out[name].astype(str).groupby(keys).transform("nunique")
            diversity.append(Diversity(name, int(l_per_row.min()), int((l_per_row == 1).sum())))

    scan = pii.scan_frame(out, label or "deidentified")
    flagged = [{"column": c.column, "type": c.pii_type, "category": c.category,
                "evidence": c.evidence} for c in scan.columns if c.pii_type]  # fmt: skip
    in_text: dict[str, int] = {}
    for f in scan.findings:
        in_text[f.pii_type] = in_text.get(f.pii_type, 0) + 1
    pseudonymized = [a["output"] for a in actions if a["action"] == "pseudonymize"]
    rescan = {
        "columns": flagged,
        "items_in_text": in_text,
        # A pseudonym column is flagged by its name; it is reported apart, as what it is.
        "pseudonymized_columns": pseudonymized,
        "direct_identifier_columns": [x["column"] for x in flagged
                                      if x["category"] == "direct"
                                      and x["column"] not in pseudonymized],
    }  # fmt: skip
    notes = [
        "k-anonymity protects against matching records on the quasi-identifiers named in "
        "the plan. It does not stop someone from learning a sensitive value when everyone "
        "in a group shares it; the diversity figures show where that happens.",
        "k counts records, not people. When one person has several records, a group of k "
        "records can hold fewer than k people: count people per group before release.",
        "Redaction removes what the scanner finds. The scanner can miss personal "
        "information written in unusual ways, so read a sample of the free text before "
        "release.",
    ]
    if used_key:
        notes.append(
            "Pseudonyms can be linked back to people by anyone holding the key: keep the key "
            "file with the data custodian, never with the release."
        )
    result = DeidResult(md.id if md else label, plan.purpose, len(df), len(out), actions, kanon,
                        diversity, rescan, notes)  # fmt: skip
    return out, result


def markdown(r: DeidResult) -> str:
    lines = [f"# De-identification: {r.dataset}", "", f"Purpose of the release: {r.purpose}", "",
             f"{r.rows_in:,} rows in, {r.rows_out:,} rows out.", "",
             "| Field | Action | In the output as | Detail |", "|---|---|---|---|"]  # fmt: skip
    for a in r.actions:
        lines.append(f"| {a['field']} | {a['action']} | {a['output'] or '-'} | {a['detail']} |")
    k = r.kanon
    if k:
        result = "met" if k.achieved else "NOT met"
        lines += ["", f"## k-anonymity (k = {k.k}): {result}", "",
                  f"Quasi-identifiers: {', '.join(k.quasi_identifiers)}. Generalized to: "
                  + ", ".join(f"{q} {lv}" for q, lv in k.levels.items()) + "."]  # fmt: skip
        if k.steps:
            lines.append(f"Steps taken beyond the plan: {'; '.join(k.steps)}.")
        lines += [
            f"{k.classes:,} groups of records share quasi-identifier values; the smallest "
            f"holds {k.smallest_class:,} records and the average {k.average_class}.",
            f"{k.suppressed_rows:,} records ({k.suppressed_share * 100:.1f}%) were suppressed "
            "because their group was smaller than k.",
            f"Precision kept on the quasi-identifiers: {k.precision * 100:.0f}% "
            "(100% means no generalization).",
        ]
    if r.diversity:
        lines += ["", "## Sensitive fields within groups", "",
                  "| Field | Fewest distinct values in a group | Rows in groups where all share "
                  "one value |", "|---|---|---|"]  # fmt: skip
        lines += [f"| {d.field} | {d.smallest_l} | {d.rows_in_uniform_classes:,} |"
                  for d in r.diversity]  # fmt: skip
    rs = r.rescan
    lines += ["", "## Scan of the output", ""]
    direct = rs.get("direct_identifier_columns", [])
    lines.append("Direct identifiers left: " + (", ".join(direct) if direct else "none") + ".")
    if rs.get("pseudonymized_columns"):
        lines.append("Pseudonymized (linkable only with the key): "
                     + ", ".join(rs["pseudonymized_columns"]) + ".")  # fmt: skip
    quasi = [c["column"] for c in rs.get("columns", []) if c["category"] != "direct"]
    if quasi:
        lines.append("Other columns the scanner flags: " + ", ".join(quasi) + ".")
    items = rs.get("items_in_text", {})
    lines.append("Personal information found in free text: "
                 + (", ".join(f"{n:,} {t}" for t, n in items.items()) if items else "none")
                 + ".")  # fmt: skip
    lines += ["", "## What this does not cover", ""] + [f"- {n}" for n in r.notes]
    return "\n".join(lines) + "\n"


def write(
    out_df: pd.DataFrame, r: DeidResult, out_dir: str | Path, include_data: bool = True
) -> list[Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = r.dataset or "table"
    paths = []
    if include_data:
        data = out_dir / f"{stem}.deidentified.csv"
        out_df.to_csv(data, index=False, lineterminator="\n")
        paths.append(data)
    j = out_dir / f"{stem}.deidentification.json"
    j.write_text(json.dumps(asdict(r), indent=2) + "\n", encoding="utf-8", newline="\n")
    m = out_dir / f"{stem}.deidentification.md"
    m.write_text(markdown(r), encoding="utf-8", newline="\n")
    return paths + [j, m]
