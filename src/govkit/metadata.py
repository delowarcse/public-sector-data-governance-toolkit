"""A metadata standard for datasets, and a validator that checks it against the data.

Each dataset gets one YAML file that says what it is, who answers for it, how
it is classified, how long it is kept, where it came from, and what each
column means. `validate` reads the file, checks it against the standard, then
opens the data it points to and checks the two against each other: every
column described, values of the declared type, and personal information
marked where the scanner finds it. Problems come back as coded checks
(M001 to M020) with a severity and a plain message.

The standard borrows its terms from W3C DCAT where one exists (title,
keyword, publisher, contact point, licence, access rights, frequency,
temporal and spatial coverage, distribution), so `to_dcat` can publish a
catalogue entry without a translation table.
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Annotated, Any, Literal

import pandas as pd
import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from govkit import pii, values
from govkit.io import DataError, read_table

Classification = Literal["public", "protected-a", "protected-b", "protected-c"]
Access = Literal["open", "restricted", "internal"]
Frequency = Literal[
    "daily", "weekly", "monthly", "quarterly", "semiannual", "annual", "irregular", "continuous",
    "one-time",
]  # fmt: skip
FieldType = Literal["string", "integer", "number", "boolean", "date", "category", "identifier"]
PIType = Literal[
    "PERSON_NAME", "EMAIL", "PHONE", "HEALTH_NUMBER", "SIN", "STREET_ADDRESS", "IDENTIFIER",
    "POSTAL_CODE", "DATE_OF_BIRTH", "GENDER", "SENSITIVE", "none",
]  # fmt: skip
FREQUENCY_DAYS = {"daily": 1, "weekly": 7, "monthly": 31, "quarterly": 92, "semiannual": 183,
                  "annual": 366}  # fmt: skip
EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$"
# Text that must be filled in: an empty title or owner is as bad as a missing one.
Text = Annotated[str, Field(min_length=1)]


class _Model(BaseModel):
    # Unknown keys are refused so a typo ("clasification") is reported, not ignored.
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Contact(_Model):
    name: Text = Field(description="A team or position people can write to, not a named person.")
    email: str = Field(pattern=EMAIL_PATTERN)
    phone: str | None = None


class Roles(_Model):
    owner: Text = Field(description="Accountable for the dataset; decides who may use it and why.")
    steward: Text = Field(description="Looks after it day to day: metadata, quality, requests.")
    custodian: Text = Field(description="Runs the systems that store it: security and backups.")


class PIA(_Model):
    status: Literal["not-started", "in-progress", "completed", "not-required"]
    reference: str | None = Field(None, description="Where the assessment is filed.")
    date: dt.date | None = None


class PersonalInformation(_Model):
    purpose: Text = Field(description="Why the personal information is collected and used.")
    legal_authority: Text = Field(
        description="The law that authorizes collecting it: a section of POPA or a program act."
    )
    pia: PIA
    shared_with: list[str] = Field(default_factory=list)


class Retention(_Model):
    schedule: Text = Field(description="The records retention schedule that covers the dataset.")
    period: Text = Field(description='How long it is kept, e.g. "7 years after the file closes".')
    disposition: Literal["destroy", "archive", "transfer", "review"]


class Licence(_Model):
    name: Text
    url: str | None = None


class Coverage(_Model):
    start: dt.date | None = None
    end: dt.date | None = None


class Distribution(_Model):
    path: str | None = Field(None, description="The data file, relative to this metadata file.")
    sheet: str | None = None
    table: str | None = None
    format: str | None = None
    download_url: str | None = None

    @model_validator(mode="after")
    def _somewhere(self):
        if not self.path and not self.download_url:
            raise ValueError("give the data's path, its download_url, or both")
        return self


class FieldSpec(_Model):
    name: Text
    description: str = Field(min_length=1)
    type: FieldType = "string"
    format: str | None = Field(
        None, description='For dates: a strftime pattern such as "%d/%m/%Y", or "excel-serial".'
    )
    unit: str | None = None
    allowed_values: list[str] | None = None
    missing_values: list[str] = Field(
        default_factory=list, description='Text that means "no value" here, such as "-" or "null".'
    )
    required: bool = False
    unique: bool = False
    personal_information: PIType | None = Field(
        None, description='The kind of personal information, or "none" once reviewed and cleared.'
    )
    purpose: str | None = Field(None, description="Why this field is needed (data minimization).")
    note: str | None = None

    @field_validator("allowed_values", "missing_values", mode="before")
    @classmethod
    def _as_text(cls, v):
        if v is None:
            return v
        for item in v:
            if item is None or isinstance(item, bool):
                raise ValueError(
                    "quote values such as 'TRUE', 'no' or 'null' in YAML; unquoted, YAML reads "
                    "them as true, false or empty"
                )
        return [str(item) for item in v]


class DatasetMetadata(_Model):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    title: Text
    description: Text
    keywords: list[Text] = Field(min_length=1)
    theme: Text
    publisher: Text
    contact: Contact
    roles: Roles
    classification: Classification
    access: Access
    contains_personal_information: bool
    personal_information: PersonalInformation | None = None
    licence: Licence | None = None
    landing_page: str | None = None
    update_frequency: Frequency
    issued: dt.date
    modified: dt.date
    temporal_coverage: Coverage | None = None
    spatial_coverage: str | None = None
    language: list[str] = Field(default_factory=lambda: ["en"])
    retention: Retention
    lineage: Text = Field(description="Where the data comes from and what was done to it.")
    distribution: Distribution
    quality_rules: str | None = Field(None, description="A quality rules file, relative to this.")
    deidentification: str | None = Field(None, description="A de-identification plan file.")
    fields: list[FieldSpec] = Field(min_length=1)
    extra: dict[str, Any] = Field(default_factory=dict, description="Your own keys go here.")

    @field_validator("fields")
    @classmethod
    def _unique_names(cls, v):
        names = [f.name for f in v]
        twice = sorted({n for n in names if names.count(n) > 1})
        if twice:
            raise ValueError(f"fields listed twice: {', '.join(twice)}")
        return v

    def field(self, name: str) -> FieldSpec | None:
        return next((f for f in self.fields if f.name == name), None)


class MetadataError(ValueError):
    def __init__(self, path: Path, problems: list[tuple[str, str]]):
        self.path = path
        self.problems = problems
        lines = "\n".join(f"  {where or '(file)'}: {msg}" for where, msg in problems)
        super().__init__(f"{path} does not follow the metadata standard:\n{lines}")


# Lists whose items have a name, and the key that holds it.
NAMED_LISTS = {"fields": "name", "rules": "id"}


def _where(loc: tuple, raw: object = None) -> str:
    out = ""
    for part in loc:
        out += f"[{part}]" if isinstance(part, int) else (f".{part}" if out else str(part))
    # A position such as fields[17] means little in a file with dozens of items;
    # the item's name finds it.
    if len(loc) > 1 and loc[0] in NAMED_LISTS and isinstance(loc[1], int):
        try:
            name = raw[loc[0]][loc[1]].get(NAMED_LISTS[loc[0]])
        except (TypeError, KeyError, IndexError, AttributeError):
            name = None
        if name:
            out += f" ({name})"
    return out


def _friendly(err: dict) -> str:
    kind, ctx = err["type"], err.get("ctx", {})
    if kind == "missing":
        return "is required"
    if kind == "extra_forbidden":
        return "is not part of the standard (check the spelling, or put your own keys under extra)"
    if kind == "literal_error":
        return f"must be one of: {ctx.get('expected', '')}".replace("'", "")
    if kind == "string_pattern_mismatch":
        if ctx.get("pattern") == EMAIL_PATTERN:
            return "is not an e-mail address"
        return "must be lower-case letters, digits, hyphens or underscores, e.g. school-enrolment"
    if kind.startswith("date"):
        return "is not a date: write it as YYYY-MM-DD"
    if kind == "string_too_short":
        return "is empty: fill it in"
    if kind == "too_short":
        return "needs at least one entry"
    if kind in ("model_type", "dict_type", "model_attributes_type"):
        return "should hold key: value lines, not a single value"
    if kind == "list_type":
        return "should be a list: [a, b], or one '- item' per line"
    if kind == "string_type":
        return "should be a single piece of text"
    if kind in ("int_type", "int_parsing", "int_from_float"):
        return "should be a whole number"
    if kind in ("float_type", "float_parsing"):
        return "should be a number"
    if kind in ("bool_type", "bool_parsing"):
        return "should be true or false"
    return err["msg"].removeprefix("Value error, ")


def load(path: str | Path) -> DatasetMetadata:
    path = Path(path)
    if not path.exists():
        raise MetadataError(path, [("", "file not found")])
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        where = f"line {mark.line + 1}" if mark else ""
        problem = getattr(exc, "problem", exc)
        raise MetadataError(path, [(where, f"is not valid YAML: {problem}")]) from None
    if not isinstance(raw, dict):
        raise MetadataError(path, [("", "should hold a mapping of keys (id, title, ...)")])
    try:
        return DatasetMetadata.model_validate(raw)
    except ValidationError as exc:
        problems = [(_where(e["loc"], raw), _friendly(e)) for e in exc.errors()]
        raise MetadataError(path, problems) from None


# --------------------------------------------------------------------------
# Validation
# --------------------------------------------------------------------------

CHECKS = {
    "M001": "The file follows the metadata standard",
    "M002": "The data it describes can be read",
    "M003": "Every column in the data is described",
    "M004": "Every described field is in the data",
    "M005": "Values match the declared type",
    "M006": "Values are among the allowed values",
    "M007": "Required fields are filled in",
    "M008": "Fields marked unique have no repeats",
    "M009": "Columns the scanner finds personal information in are marked",
    "M010": "Free text with personal information in it is marked",
    "M011": "Personal information is declared when present",
    "M012": "Declared personal information can be found",
    "M013": "Purpose, legal authority and PIA are recorded for personal information",
    "M014": "Every personal information field states its purpose",
    "M015": "Open or public data holds no personal information",
    "M016": "The privacy impact assessment is complete",
    "M017": "Open data has a licence",
    "M018": "The data is as current as its update frequency promises",
    "M019": "Dates are in order and not in the future",
    "M020": "Every dataset id is unique",
}


@dataclass
class Check:
    code: str
    severity: str  # error, warning
    message: str
    where: str = ""


@dataclass
class Validation:
    path: str
    metadata: DatasetMetadata | None
    checks: list[Check] = field(default_factory=list)
    rows: int | None = None
    reviewed: list[str] = field(default_factory=list)
    scan: pii.ScanResult | None = None

    @property
    def errors(self) -> list[Check]:
        return [c for c in self.checks if c.severity == "error"]

    @property
    def warnings(self) -> list[Check]:
        return [c for c in self.checks if c.severity == "warning"]

    @property
    def ok(self) -> bool:
        return not self.errors

    def data_path(self) -> Path | None:
        if self.metadata is None or not self.metadata.distribution.path:
            return None
        return Path(self.path).parent / self.metadata.distribution.path


def _examples(s: pd.Series, spec: FieldSpec, n: int = 3) -> str:
    shown = list(dict.fromkeys(s.astype(str)))[:n]
    if spec.personal_information not in (None, "none"):
        shown = [pii.mask(v, spec.personal_information) for v in shown]
    return ", ".join(repr(v) for v in shown)


def _check_values(df: pd.DataFrame, md: DatasetMetadata, out: list[Check]) -> None:
    # Warnings, not errors: the description may be right and the data wrong.
    # The quality report turns the same declarations into scored rules.
    for spec in md.fields:
        if spec.name not in df.columns:
            continue
        where = f"fields.{spec.name}"
        filled = values.present(df[spec.name], spec.missing_values)
        bad = filled[~values.conforms(filled, spec.type, spec.format)]
        if len(bad):
            how = f" in the format {spec.format}" if spec.format else ""
            out.append(
                Check(
                    "M005",
                    "warning",
                    f"{len(bad):,} of {len(filled):,} values are not "
                    f"{spec.type}s{how}, e.g. {_examples(bad, spec)}",
                    where,
                )
            )
        if spec.allowed_values is not None:
            outside = filled[~filled.isin(spec.allowed_values)]
            if len(outside):
                out.append(
                    Check(
                        "M006",
                        "warning",
                        f"{len(outside):,} values are not among the "
                        f"allowed values, e.g. {_examples(outside, spec)}",
                        where,
                    )
                )
        if spec.required:
            missing = len(df) - len(filled)
            if missing:
                out.append(
                    Check(
                        "M007", "warning", f"{missing:,} of {len(df):,} rows have no value", where
                    )
                )
        if spec.unique:
            repeats = filled[filled.duplicated(keep=False)]
            if len(repeats):
                out.append(
                    Check(
                        "M008",
                        "warning",
                        f"{repeats.nunique():,} values appear more than "
                        f"once, e.g. {_examples(repeats, spec)}",
                        where,
                    )
                )


def _check_personal(df: pd.DataFrame, md: DatasetMetadata, v: Validation) -> None:
    out = v.checks
    declared = {f.name for f in md.fields if f.personal_information not in (None, "none")}
    v.reviewed = [f.name for f in md.fields if f.personal_information == "none"]
    scan = pii.scan_frame(df, Path(v.path).stem, allow=v.reviewed)
    v.scan = scan
    flagged = {c.column: c for c in scan.columns if c.pii_type and c.column not in v.reviewed}
    in_text: dict[str, dict[str, int]] = {}
    for f in scan.findings:
        if f.column not in v.reviewed:
            in_text.setdefault(f.column, {}).setdefault(f.pii_type, 0)
            in_text[f.column][f.pii_type] += 1
    for col, c in flagged.items():
        if col not in declared:
            out.append(
                Check(
                    "M009",
                    "error",
                    f"the scanner finds {pii.TYPES[c.pii_type][1]} in "
                    f"this column ({c.evidence}); mark it with personal_information: "
                    f"{c.pii_type}, or with none and a note once reviewed",
                    f"fields.{col}",
                )
            )
    for col, counts in in_text.items():
        if col not in declared:
            found = ", ".join(f"{n:,} {t}" for t, n in sorted(counts.items()))
            out.append(
                Check(
                    "M010",
                    "warning",
                    f"the scanner finds personal information in the "
                    f"text ({found}); redact it, or mark the column",
                    f"fields.{col}",
                )
            )
    present = bool(declared or flagged or in_text)
    if present and not md.contains_personal_information:
        out.append(
            Check(
                "M011",
                "error",
                "the data holds personal information, but contains_personal_information is false",
                "contains_personal_information",
            )
        )
    if md.contains_personal_information and not present:
        out.append(
            Check(
                "M012",
                "warning",
                "contains_personal_information is true, but no field is "
                "marked and the scanner finds none",
                "contains_personal_information",
            )
        )
    if present and (md.classification == "public" or md.access == "open"):
        out.append(
            Check(
                "M015",
                "error",
                f"the data holds personal information but is classified "
                f"{md.classification} with {md.access} access",
                "classification",
            )
        )


def _check_metadata(md: DatasetMetadata, today: dt.date, out: list[Check]) -> None:
    if md.contains_personal_information:
        if md.personal_information is None:
            out.append(
                Check(
                    "M013",
                    "error",
                    "add a personal_information section with the "
                    "purpose, legal authority and PIA status",
                    "personal_information",
                )
            )
        elif md.personal_information.pia.status not in ("completed", "not-required"):
            out.append(
                Check(
                    "M016",
                    "warning",
                    f"the privacy impact assessment is {md.personal_information.pia.status}",
                    "personal_information.pia",
                )
            )
        if md.classification == "public" or md.access == "open":
            out.append(
                Check(
                    "M015",
                    "error",
                    "contains_personal_information is true but the data "
                    f"is classified {md.classification} with {md.access} access",
                    "classification",
                )
            )
    for spec in md.fields:
        if spec.personal_information not in (None, "none") and not spec.purpose:
            out.append(
                Check(
                    "M014",
                    "error",
                    "this field holds personal information: say why it "
                    "is needed (purpose), or drop it",
                    f"fields.{spec.name}",
                )
            )
    if md.access == "open" and md.licence is None:
        out.append(Check("M017", "error", "open data needs a licence", "licence"))
    days = FREQUENCY_DAYS.get(md.update_frequency)
    if days:
        # A quarter of the period (at least a week) allows for publishing late.
        allowed = days + max(7, days // 4)
        age = (today - md.modified).days
        if age > allowed:
            out.append(
                Check(
                    "M018",
                    "warning",
                    f"last modified {md.modified} ({age} days ago), "
                    f"but updated {md.update_frequency}",
                    "modified",
                )
            )
    if md.issued > md.modified:
        out.append(
            Check(
                "M019", "error", f"issued ({md.issued}) is after modified ({md.modified})", "issued"
            )
        )
    for name, d in (("issued", md.issued), ("modified", md.modified)):
        if d > today:
            out.append(Check("M019", "error", f"{name} ({d}) is in the future", name))
    tc = md.temporal_coverage
    if tc and tc.start and tc.end and tc.start > tc.end:
        out.append(
            Check("M019", "error", "temporal_coverage starts after it ends", "temporal_coverage")
        )


def validate(
    path: str | Path,
    today: dt.date | None = None,
    data_path: str | Path | None = None,
    read_data: bool = True,
) -> Validation:
    """Check one metadata file against the standard and against the data it describes.

    `data_path` checks another copy of the data (the full file, say) instead of
    the one the metadata names. With `read_data` False only the metadata is
    checked, for repositories that hold metadata but keep the data elsewhere.
    """
    today = today or dt.date.today()
    path = Path(path)
    try:
        md = load(path)
    except MetadataError as exc:
        return Validation(str(path), None, [Check("M001", "error", m, w) for w, m in exc.problems])
    v = Validation(str(path), md)
    _check_metadata(md, today, v.checks)
    for key in ("quality_rules", "deidentification"):
        ref = getattr(md, key)
        if ref and not (path.parent / ref).exists():
            v.checks.append(
                Check(
                    "M002",
                    "error",
                    f"{ref} not found (paths are relative to the metadata file)",
                    key,
                )
            )
    data_path = Path(data_path) if data_path else v.data_path()
    if not read_data:
        pass
    elif data_path is None:
        v.checks.append(
            Check(
                "M002",
                "warning",
                "no local copy of the data (distribution.path), so its fields could not be checked",
                "distribution.path",
            )
        )
    else:
        try:
            table = read_table(data_path, sheet=md.distribution.sheet, table=md.distribution.table)
        except DataError as exc:
            v.checks.append(Check("M002", "error", str(exc), "distribution.path"))
        else:
            df = table.frame
            v.rows = len(df)
            described = {f.name for f in md.fields}
            for col in df.columns:
                if col not in described:
                    v.checks.append(
                        Check(
                            "M003",
                            "error",
                            "this column is in the data but not described in fields",
                            f"fields.{col}",
                        )
                    )
            for spec in md.fields:
                if spec.name not in df.columns:
                    v.checks.append(
                        Check(
                            "M004",
                            "error",
                            "described in fields but not in the data",
                            f"fields.{spec.name}",
                        )
                    )
            _check_values(df, md, v.checks)
            _check_personal(df, md, v)
    # One finding per problem: the data-based M015 repeats the declared one.
    seen: set[tuple[str, str]] = set()
    unique: list[Check] = []
    for c in v.checks:
        if (c.code, c.where) not in seen:
            seen.add((c.code, c.where))
            unique.append(c)
    v.checks = sorted(unique, key=lambda c: (c.code, c.where))
    return v


def find_files(paths: list[str | Path]) -> list[Path]:
    """Metadata files named directly, or every .yaml and .yml file inside named folders."""
    out: list[Path] = []
    for p in map(Path, paths):
        if p.is_dir():
            out += sorted(q for q in p.rglob("*") if q.suffix in (".yaml", ".yml"))
        else:
            out.append(p)
    return out


def validate_many(
    paths: list[str | Path],
    today: dt.date | None = None,
    data_paths: dict[str, Path] | None = None,
    read_data: bool = True,
) -> list[Validation]:
    results = []
    for p in find_files(paths):
        other = None
        if data_paths:
            try:
                other = data_paths.get(load(p).id)
            except MetadataError:
                other = None
        results.append(validate(p, today, other, read_data))
    by_id: dict[str, list[Validation]] = {}
    for r in results:
        if r.metadata:
            by_id.setdefault(r.metadata.id, []).append(r)
    for ident, group in by_id.items():
        if len(group) > 1:
            for r in group:
                others = ", ".join(Path(o.path).name for o in group if o is not r)
                r.checks.append(
                    Check("M020", "error", f"the id {ident!r} is also used by {others}", "id")
                )
    return results


# --------------------------------------------------------------------------
# Reports and exports
# --------------------------------------------------------------------------


def report_dict(v: Validation) -> dict:
    return {
        "path": v.path,
        "id": v.metadata.id if v.metadata else None,
        "title": v.metadata.title if v.metadata else None,
        "ok": v.ok,
        "errors": len(v.errors),
        "warnings": len(v.warnings),
        "rows": v.rows,
        "reviewed_not_personal": v.reviewed,
        "checks": [asdict(c) for c in v.checks],
    }


def markdown(results: list[Validation]) -> str:
    lines = ["# Metadata validation", ""]
    lines += ["| Metadata file | Dataset | Result | Errors | Warnings |", "|---|---|---|---|---|"]
    for r in results:
        title = r.metadata.title if r.metadata else "(could not be read)"
        result = "pass" if r.ok else "fail"
        lines.append(
            f"| {Path(r.path).name} | {title} | {result} | {len(r.errors)} | {len(r.warnings)} |"
        )
    for r in results:
        lines += ["", f"## {Path(r.path).name}", ""]
        if not r.checks:
            lines.append("All checks pass.")
        for c in r.checks:
            where = f" `{c.where}`" if c.where else ""
            lines.append(f"- **{c.code} {c.severity}**{where}: {c.message}")
        if r.reviewed:
            lines += [
                "",
                "Reviewed and marked as not personal information: "
                + ", ".join(f"`{n}`" for n in r.reviewed)
                + ".",
            ]
    lines += ["", "## The checks", "", "| Code | Checks that |", "|---|---|"]
    lines += [f"| {code} | {text} |" for code, text in CHECKS.items()]
    return "\n".join(lines) + "\n"


def write_report(results: list[Validation], out_dir: str | Path) -> list[Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    j = out_dir / "metadata_validation.json"
    j.write_text(
        json.dumps([report_dict(r) for r in results], indent=2, default=str) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    m = out_dir / "metadata_validation.md"
    m.write_text(markdown(results), encoding="utf-8", newline="\n")
    return [j, m]


def json_schema() -> dict:
    schema = DatasetMetadata.model_json_schema()
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    schema["title"] = "govkit dataset metadata"
    return schema


FREQ_URI = "http://purl.org/cld/freq/"


def to_dcat(md: DatasetMetadata, base_url: str = "") -> dict:
    """A DCAT catalogue entry (JSON-LD) for one dataset."""
    d = md.distribution
    dist: dict[str, Any] = {"@type": "dcat:Distribution", "dct:title": md.title}
    if d.download_url:
        dist["dcat:downloadURL"] = {"@id": d.download_url}
    elif d.path and base_url:
        dist["dcat:accessURL"] = {"@id": base_url.rstrip("/") + "/" + Path(d.path).name}
    fmt = d.format or (Path(d.path).suffix.lstrip(".").upper() if d.path else None)
    if fmt:
        dist["dct:format"] = fmt
    if md.licence and md.licence.url:
        dist["dct:license"] = {"@id": md.licence.url}
    entry: dict[str, Any] = {
        "@type": "dcat:Dataset",
        "dct:identifier": md.id,
        "dct:title": md.title,
        "dct:description": md.description,
        "dcat:keyword": md.keywords,
        "dcat:theme": md.theme,
        "dct:publisher": {"@type": "foaf:Agent", "foaf:name": md.publisher},
        "dcat:contactPoint": {
            "@type": "vcard:Kind",
            "vcard:fn": md.contact.name,
            "vcard:hasEmail": {"@id": f"mailto:{md.contact.email}"},
        },
        "dct:accessRights": md.access,
        "dct:issued": {"@value": md.issued.isoformat(), "@type": "xsd:date"},
        "dct:modified": {"@value": md.modified.isoformat(), "@type": "xsd:date"},
        "dct:language": [
            {"@id": f"http://id.loc.gov/vocabulary/iso639-1/{code}"} for code in md.language
        ],
        "dct:provenance": {"@type": "dct:ProvenanceStatement", "rdfs:label": md.lineage},
        "dcat:distribution": [dist],
    }
    if md.update_frequency in FREQUENCY_DAYS or md.update_frequency in ("irregular", "continuous"):
        entry["dct:accrualPeriodicity"] = {"@id": FREQ_URI + md.update_frequency}
    if md.licence:
        entry["dct:license"] = {"@id": md.licence.url} if md.licence.url else md.licence.name
    if md.landing_page:
        entry["dcat:landingPage"] = {"@id": md.landing_page}
    if md.spatial_coverage:
        entry["dct:spatial"] = md.spatial_coverage
    tc = md.temporal_coverage
    if tc and (tc.start or tc.end):
        period: dict[str, Any] = {"@type": "dct:PeriodOfTime"}
        if tc.start:
            period["dcat:startDate"] = {"@value": tc.start.isoformat(), "@type": "xsd:date"}
        if tc.end:
            period["dcat:endDate"] = {"@value": tc.end.isoformat(), "@type": "xsd:date"}
        entry["dct:temporal"] = period
    return entry


DCAT_CONTEXT = {
    "dcat": "http://www.w3.org/ns/dcat#",
    "dct": "http://purl.org/dc/terms/",
    "foaf": "http://xmlns.com/foaf/0.1/",
    "vcard": "http://www.w3.org/2006/vcard/ns#",
    "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
    "xsd": "http://www.w3.org/2001/XMLSchema#",
}


def dcat_catalogue(entries: list[DatasetMetadata], title: str, base_url: str = "") -> dict:
    return {
        "@context": DCAT_CONTEXT,
        "@type": "dcat:Catalog",
        "dct:title": title,
        "dcat:dataset": [to_dcat(md, base_url) for md in entries],
    }
