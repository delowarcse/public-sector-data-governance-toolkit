"""A data minimization review: is each piece of personal information needed, and for what?

The review puts every column next to the purpose the metadata gives for it,
marks the personal information (as declared, or as the scanner finds it),
and points out what a privacy reviewer would ask about: personal information
with no stated purpose, several fields kept for the same purpose, free text
that holds identifiers, and how many records the quasi-identifiers (date of
birth, postal code, gender) single out on their own.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

import pandas as pd

from govkit import pii
from govkit.metadata import DatasetMetadata


@dataclass
class FieldReview:
    field: str
    personal_information: str
    category: str
    source: str  # declared, scanner, or empty
    purpose: str
    finding: str
    action: str


@dataclass
class Minimization:
    dataset: str
    title: str
    rows: int
    fields: list[FieldReview]
    shared_purposes: list[dict] = field(default_factory=list)
    quasi_identifiers: list[str] = field(default_factory=list)
    unique_on_quasi: float | None = None
    text_findings: dict[str, dict[str, int]] = field(default_factory=dict)

    @property
    def without_purpose(self) -> list[FieldReview]:
        return [f for f in self.fields if f.personal_information and not f.purpose]


ACTIONS = {
    "direct": "keep for the program; drop or pseudonymize before sharing",
    "quasi": "keep for the program; generalize before sharing",
    "sensitive": "keep with restricted access; drop before sharing unless the purpose needs it",
}


def review(df: pd.DataFrame, md: DatasetMetadata | None = None, label: str = "") -> Minimization:
    reviewed = [f.name for f in md.fields if f.personal_information == "none"] if md else []
    scan = pii.scan_frame(df, label or (md.id if md else "table"), allow=reviewed)
    flagged = {c.column: c for c in scan.columns if c.pii_type and c.column not in reviewed}
    in_text: dict[str, dict[str, int]] = {}
    for f in scan.findings:
        if f.column not in reviewed:
            counts = in_text.setdefault(f.column, {})
            counts[f.pii_type] = counts.get(f.pii_type, 0) + 1
    out = []
    for col in df.columns:
        spec = md.field(col) if md else None
        declared = spec.personal_information if spec else None
        purpose = (spec.purpose or "").strip() if spec else ""
        if declared == "none":
            pi, source = "", "declared"
        elif declared:
            pi, source = declared, "declared"
        elif col in flagged:
            pi, source = flagged[col].pii_type, "scanner"
        else:
            pi, source = "", "scanner" if col in in_text else ""
        category = pii.TYPES[pi][0] if pi else ""
        if not pi:
            finding = "Not personal information on its own."
            if declared == "none":
                finding = "Reviewed and recorded as not personal information."
            action = "keep"
            if col in in_text:
                finding = "Not marked as personal information."
                action = "mark it in the metadata"
        elif source == "scanner" and col in flagged:
            c = flagged[col]
            finding = (f"The scanner finds {pii.TYPES[pi][1]} here ({c.evidence}), but the "
                       "metadata does not mark it.")  # fmt: skip
            action = "mark it in the metadata with its purpose, or drop it"
        elif not purpose:
            finding = f"Holds {pii.TYPES[pi][1]}, and no purpose is stated for it."
            action = "drop it, or state why it is needed"
        else:
            finding = f"Holds {pii.TYPES[pi][1]}. Stated purpose: {purpose}"
            action = ACTIONS[category]
        if col in in_text:
            kinds = ", ".join(f"{n:,} {t}" for t, n in sorted(in_text[col].items()))
            finding += f" Free text holds personal information: {kinds}."
            action = "redact the free text before any sharing; " + action
        out.append(FieldReview(col, pi, category, source, purpose, finding, action))

    by_purpose: dict[str, list[str]] = {}
    for f in out:
        if f.personal_information and f.purpose:
            by_purpose.setdefault(f.purpose.lower().rstrip("."), []).append(f.field)
    shared = [{"purpose": next(x.purpose for x in out if x.field == cols[0]), "fields": cols}
              for cols in by_purpose.values() if len(cols) > 1]  # fmt: skip

    quasi = [f.field for f in out if f.category == "quasi"]
    unique = None
    if quasi and len(df):
        keys = df[quasi].astype(object).fillna("(missing)").astype(str).agg("|".join, axis=1)
        unique = round(float((keys.map(keys.value_counts()) == 1).mean()), 4)
    return Minimization(md.id if md else label, md.title if md else label, len(df), out, shared,
                        quasi, unique, in_text)  # fmt: skip


def markdown(m: Minimization) -> str:
    pi = [f for f in m.fields if f.personal_information or f.field in m.text_findings]
    lines = [
        f"# Data minimization review: {m.title}",
        "",
        f"{len(pi)} of {len(m.fields)} fields hold personal information. "
        f"{len(m.without_purpose)} of them have no stated purpose. Purposes come from the "
        "metadata; findings marked as the scanner's were found in the data.",
        "",
        "| Field | Personal information | Kind | Finding | Suggested action |",
        "|---|---|---|---|---|",
    ]
    for f in m.fields:
        lines.append(f"| {f.field} | {f.personal_information or '-'} | {f.category or '-'} | "
                     f"{f.finding} | {f.action} |")  # fmt: skip
    if m.shared_purposes:
        lines += ["", "## Fields kept for the same purpose", ""]
        lines.append("Several fields serving one purpose may be more than the purpose needs.")
        lines += [""] + [f"- {', '.join(s['fields'])}: \"{s['purpose']}\""
                         for s in m.shared_purposes]  # fmt: skip
    if m.quasi_identifiers:
        lines += ["", "## Records singled out by quasi-identifiers", ""]
        lines.append(f"Taken together, {', '.join(m.quasi_identifiers)} single out "
                     f"{m.unique_on_quasi * 100:.1f}% of the {m.rows:,} records: those records "
                     "are the only ones with their combination of values, so anyone who knows "
                     "a person's values could find their record. Generalize these fields (year "
                     "of birth, the first three characters of the postal code) before sharing; "
                     "`govkit deidentify` does this and checks k-anonymity.")  # fmt: skip
    return "\n".join(lines) + "\n"


def write(m: Minimization, out_dir: str | Path) -> list[Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = m.dataset or "table"
    j = out_dir / f"{stem}.minimization.json"
    j.write_text(json.dumps(asdict(m), indent=2) + "\n", encoding="utf-8", newline="\n")
    md_path = out_dir / f"{stem}.minimization.md"
    md_path.write_text(markdown(m), encoding="utf-8", newline="\n")
    return [j, md_path]
