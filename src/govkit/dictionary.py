"""A data dictionary built from the data itself, with the people's descriptions merged in.

Profiling gives what can be counted (type, missing values, distinct values,
ranges, an example); the metadata file gives what only people know (what a
field means, its unit, why it is collected). Where there is no metadata yet,
the dictionary is a draft: types are guessed and the scanner's findings stand
in for the personal information column, so a steward has something to
correct instead of a blank page. Examples of personal information are masked,
and free text that holds it is never quoted.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

import pandas as pd
import yaml

from govkit import pii, values
from govkit.metadata import DatasetMetadata, FieldSpec


@dataclass
class Entry:
    field: str
    description: str
    type: str
    type_source: str  # declared or guessed
    values: str
    missing: int
    missing_share: float
    distinct: int
    example: str
    personal_information: str
    pi_source: str  # declared, scanner, or empty
    purpose: str
    unit: str
    note: str
    in_data: bool = True


@dataclass
class Dictionary:
    title: str
    rows: int
    entries: list[Entry]
    metadata: DatasetMetadata | None = None

    @property
    def draft(self) -> bool:
        return self.metadata is None


def _values_summary(s: pd.Series, ftype: str, spec: FieldSpec | None) -> str:
    if spec is not None and spec.allowed_values is not None:
        return "one of: " + ", ".join(spec.allowed_values)
    if s.empty:
        return ""
    if ftype in ("integer", "number"):
        n = pd.to_numeric(s, errors="coerce").dropna()
        if n.empty:
            return ""
        fmt = "{:,.0f}" if ftype == "integer" else "{:,.4g}"
        return f"{fmt.format(n.min())} to {fmt.format(n.max())}"
    if ftype == "date":
        d = values.parse_dates(s, spec.format if spec else None).dropna()
        return f"{d.min().date()} to {d.max().date()}" if not d.empty else ""
    if ftype in ("category", "boolean"):
        counts = s.value_counts()
        shown = ", ".join(f"{v} ({n:,})" for v, n in counts.head(10).items())
        return shown + (f", and {len(counts) - 10:,} more" if len(counts) > 10 else "")
    return f"{s.nunique():,} distinct"


def _example(s: pd.Series, pi_type: str, has_text_pi: bool) -> str:
    if s.empty:
        return ""
    if has_text_pi:
        return "(not shown: free text with personal information in it)"
    value = str(s.iloc[0])
    if pi_type and pi_type != "none":
        return pii.mask(value, pi_type)
    return value if len(value) <= 60 else value[:57] + "..."


def build(df: pd.DataFrame, md: DatasetMetadata | None = None, title: str = "") -> Dictionary:
    scan = pii.scan_frame(df, title or "table")
    flagged = {c.column: c.pii_type for c in scan.columns if c.pii_type}
    text_pi = {f.column for f in scan.findings}
    entries = []
    for col in df.columns:
        spec = md.field(col) if md else None
        missing_values = spec.missing_values if spec else []
        s = values.present(df[col], missing_values)
        if spec is not None:
            ftype, type_source = spec.type, "declared"
        else:
            ftype, type_source = values.infer_type(s), "guessed"
        if spec is not None and spec.personal_information:
            pi_type, pi_source = spec.personal_information, "declared"
        elif col in flagged:
            pi_type, pi_source = flagged[col], "scanner"
        elif col in text_pi:
            kinds = sorted({f.pii_type for f in scan.findings if f.column == col})
            pi_type, pi_source = "in text: " + ", ".join(kinds), "scanner"
        else:
            pi_type, pi_source = "", ""
        hide_text = col in text_pi and pi_type != "none"
        entries.append(
            Entry(
                field=col,
                description=spec.description if spec else "",
                type=ftype + (f" ({spec.format})" if spec and spec.format else ""),
                type_source=type_source,
                values=_values_summary(s, ftype, spec),
                missing=int(len(df) - len(s)),
                missing_share=round((len(df) - len(s)) / len(df), 4) if len(df) else 0.0,
                distinct=int(s.nunique()),
                example=_example(
                    s, pi_type if not pi_type.startswith("in text") else "", hide_text
                ),  # fmt: skip
                personal_information=pi_type,
                pi_source=pi_source,
                purpose=(spec.purpose or "") if spec else "",
                unit=(spec.unit or "") if spec else "",
                note=(spec.note or "").strip() if spec else "",
            )
        )
    if md:
        for spec in md.fields:
            if spec.name not in df.columns:
                pi_type = spec.personal_information or ""
                entries.append(
                    Entry(spec.name, spec.description, spec.type, "declared", "", 0, 0.0, 0, "",
                          pi_type, "declared", spec.purpose or "", spec.unit or "", "",
                          in_data=False)
                )  # fmt: skip
    return Dictionary(md.title if md else title, len(df), entries, md)


def _cell(text: str) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def markdown(d: Dictionary) -> str:
    lines = [f"# Data dictionary: {d.title}", ""]
    md = d.metadata
    if md is None:
        lines += [
            "> **Draft.** No metadata file was given, so types are guesses and the personal "
            "information column shows what the scanner found. Write the descriptions in a "
            "metadata file and run this again.",
            "",
        ]
    else:
        lines += [md.description.strip(), "", "| | |", "|---|---|"]
        facts = [
            ("Dataset id", md.id),
            ("Publisher", md.publisher),
            ("Owner", md.roles.owner),
            ("Steward", md.roles.steward),
            ("Custodian", md.roles.custodian),
            ("Contact", f"{md.contact.name}, {md.contact.email}"),
            ("Classification", f"{md.classification}, {md.access} access"),
            ("Personal information", "yes" if md.contains_personal_information else "no"),
            ("Updated", f"{md.update_frequency}; last modified {md.modified}"),
            ("Licence", md.licence.name if md.licence else "none stated"),
            (
                "Retention",
                f"{md.retention.period} ({md.retention.schedule}), then {md.retention.disposition}",
            ),  # fmt: skip
            ("Source", md.lineage.strip()),
        ]
        if md.personal_information:
            facts.insert(8, ("Purpose", md.personal_information.purpose.strip()))
        lines += [f"| {k} | {_cell(v)} |" for k, v in facts]
        lines.append("")
    lines += [f"{d.rows:,} rows. Missing counts include placeholders such as \"-\" where the "
              "metadata names them. Examples of personal information are masked.", ""]  # fmt: skip
    lines += ["| Field | Description | Type | Values | Missing | Example | Personal information |",
              "|---|---|---|---|---|---|---|"]  # fmt: skip
    for e in d.entries:
        if not e.in_data:
            continue
        typ = e.type + (" (guessed)" if e.type_source == "guessed" else "")
        unit = f" ({e.unit})" if e.unit else ""
        pi = e.personal_information
        if pi == "none":
            pi = "reviewed: not personal"
        elif pi and e.pi_source == "scanner":
            pi += " (scanner)"
        lines.append(
            f"| {_cell(e.field)} | {_cell(e.description or '(to be described)')}{unit} | {typ} | "
            f"{_cell(e.values)} | {e.missing:,} ({e.missing_share * 100:.1f}%) | "
            f"{_cell(e.example)} | {_cell(pi)} |"
        )
    purposes = [e for e in d.entries if e.purpose]
    if purposes:
        lines += ["", "## Why each field is collected", "", "| Field | Purpose |", "|---|---|"]
        lines += [f"| {_cell(e.field)} | {_cell(e.purpose)} |" for e in purposes]
    notes = [e for e in d.entries if e.note]
    if notes:
        lines += ["", "## Notes", ""]
        lines += [f"- **{e.field}**: {e.note}" for e in notes]
    gone = [e for e in d.entries if not e.in_data]
    if gone:
        lines += ["", "## Described but not in the data", ""]
        lines += [f"- {e.field}" for e in gone]
    return "\n".join(lines) + "\n"


def write(d: Dictionary, out_dir: str | Path, stem: str) -> list[Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    m = out_dir / f"{stem}.dictionary.md"
    m.write_text(markdown(d), encoding="utf-8", newline="\n")
    c = out_dir / f"{stem}.dictionary.csv"
    pd.DataFrame([asdict(e) for e in d.entries]).to_csv(c, index=False, lineterminator="\n")
    j = out_dir / f"{stem}.dictionary.json"
    payload = {"title": d.title, "rows": d.rows, "draft": d.draft,
               "fields": [asdict(e) for e in d.entries]}  # fmt: skip
    j.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8", newline="\n")
    return [m, c, j]


def draft_metadata(d: Dictionary, data_path: str, dataset_id: str) -> str:
    """A metadata file to fill in: what the data shows is filled, the rest left blank."""
    fields = []
    for e in d.entries:
        item = {"name": e.field, "description": "", "type": e.type.split(" ")[0]}
        if e.personal_information.startswith("in text"):
            # Free text can hold anything, so the kind to declare is a judgement
            # for whoever reviews the draft; the note tells them what was seen.
            kinds = e.personal_information.removeprefix("in text: ")
            item["note"] = (f"The scanner found personal information in this text ({kinds}): "
                            "mark the kind the field holds, or redact the text.")  # fmt: skip
        elif e.personal_information:
            item["personal_information"] = e.personal_information
            item["purpose"] = ""
        fields.append(item)
    has_pi = any(e.personal_information for e in d.entries)
    doc = {
        "id": dataset_id, "title": "", "description": "", "keywords": [], "theme": "",
        "publisher": "", "contact": {"name": "", "email": ""},
        "roles": {"owner": "", "steward": "", "custodian": ""},
        "classification": "protected-a" if has_pi else "public",
        "access": "internal", "contains_personal_information": has_pi,
        "update_frequency": "irregular", "issued": None, "modified": None,
        "retention": {"schedule": "", "period": "", "disposition": "review"},
        "lineage": "", "distribution": {"path": data_path}, "fields": fields,
    }  # fmt: skip
    if has_pi:
        doc["personal_information"] = {"purpose": "", "legal_authority": "",
                                       "pia": {"status": "not-started"}}  # fmt: skip
    head = (
        "# Draft metadata from govkit dictionary. Fill in every empty value, check the\n"
        "# guessed types and the personal information the scanner suggested, then run\n"
        "# govkit validate-metadata on this file. It fails until the blanks are filled.\n"
    )
    return head + yaml.safe_dump(doc, sort_keys=False, allow_unicode=False, width=100)
