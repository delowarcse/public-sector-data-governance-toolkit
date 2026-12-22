"""A draft privacy impact assessment (PIA) worksheet, pre-filled from what govkit knows.

The draft pulls together the metadata (purpose, authority, roles, sharing,
retention), the scan and the minimization review (what personal information
is held and whether each piece has a purpose), the quality report (how
accurate it is) and the de-identification result (what a release would
look like), then lists the risks those findings point to. Everything a tool
cannot know is left as a question for the people who run the program.

It is a starting point for the privacy office, not an assessment: it does
not decide whether a PIA is required, and it is not legal advice.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from pathlib import Path

from govkit import deid, minimize, pii, quality
from govkit.io import read_table
from govkit.metadata import DatasetMetadata
from govkit.metadata import load as load_metadata

REFERENCES = [
    ("Protection of Privacy Act (POPA), in force June 11, 2025",
     "https://www.alberta.ca/about-the-protection-of-privacy-act"),
    ("Access to Information Act (ATIA), in force June 11, 2025",
     "https://www.alberta.ca/access-to-information-act"),
    ("Office of the Information and Privacy Commissioner of Alberta: POPA, including its "
     "PIA template and guide", "https://oipc.ab.ca/legislation/popa/"),
    ("Office of the Information and Privacy Commissioner of Alberta: ATIA and POPA resources",
     "https://oipc.ab.ca/atia-popa-resources/"),
]  # fmt: skip


# Questions no tool can answer, asked where they belong in the worksheet.
QUESTIONS = {
    "purpose": [
        "Is collecting each piece of personal information authorized, and by what?",
        "Were people told why their information is collected and how it is used?",
        "Is any of it used for a purpose other than the one it was collected for?",
    ],
    "sharing": [
        "Is each disclosure authorized, and is there an agreement for it?",
        "Does any of the data, or a service that holds it, leave Canada?",
        "Who outside the program can see it (contractors, vendors, auditors)?",
    ],
    "accuracy": ["How can a person see and correct their information?"],
    "safeguards": [
        "Who has access, and is access reviewed?",
        "Is the data encrypted where it is stored and when it moves?",
        "Is access logged, and are the logs reviewed?",
        "What happens if there is a breach, and who is told?",
    ],
    "retention": ["Is disposal done and recorded when the period ends?"],
}


def _ask(topic: str) -> list[str]:
    return [""] + [f"- [ ] {q}" for q in QUESTIONS[topic]]


@dataclass
class Risk:
    risk: str
    evidence: str
    mitigation: str


@dataclass
class Inputs:
    md: DatasetMetadata
    minimization: minimize.Minimization
    quality: quality.QualityReport | None = None
    deid: deid.DeidResult | None = None
    skipped: list[str] = field(default_factory=list)


def gather(md_path: str | Path, data_paths: dict | None = None) -> Inputs:
    """Run what the metadata makes possible: scan, minimization, quality, de-identification."""
    md_path = Path(md_path)
    md = load_metadata(md_path)
    table = read_table(quality.data_path(md_path, md, data_paths), sheet=md.distribution.sheet,
                       table=md.distribution.table)  # fmt: skip
    inputs = Inputs(md, minimize.review(table.frame, md))
    if md.quality_rules:
        inputs.quality = quality.run_for_metadata(md_path, data_paths=data_paths)
    if md.deidentification:
        plan_path = md_path.parent / md.deidentification
        try:
            plan = deid.load_plan(plan_path)
            _, inputs.deid = deid.apply(table.frame, plan, md, base=plan_path.parent)
        except deid.DeidError as exc:
            inputs.skipped.append(f"The de-identification plan could not be applied: {exc}")
    return inputs


def risks(i: Inputs) -> list[Risk]:
    out = []
    m = i.minimization
    direct = [f.field for f in m.fields if f.category == "direct"]
    if direct:
        out.append(Risk(
            "People could be identified directly if the data is shared, lost or seen by "
            "someone without a need to know.",
            f"{len(direct)} fields are direct identifiers: {', '.join(direct)}.",
            "Limit access to the roles that need it; drop or pseudonymize these fields in "
            "anything that leaves the program.",
        ))  # fmt: skip
    for col, counts in m.text_findings.items():
        kinds = ", ".join(f"{n:,} {t}" for t, n in sorted(counts.items()))
        out.append(Risk(
            f"Free text in {col} holds personal information that is easy to overlook.",
            f"The scanner found {kinds} in {col}.",
            "Redact free text before sharing; ask staff to keep identifiers out of notes; "
            "read a sample after redaction.",
        ))  # fmt: skip
    ids = [f.field for f in m.fields if f.personal_information in ("HEALTH_NUMBER", "SIN")]
    sin_in_text = any("SIN" in c for c in m.text_findings.values())
    if ids or sin_in_text:
        where = ", ".join(ids) if ids else "free text"
        out.append(Risk(
            "Health numbers or social insurance numbers are held: their misuse can cause "
            "lasting harm.",
            f"Found in: {where}.",
            "Confirm each is needed for the purpose; never include them in a release; mask "
            "them on screens and in reports.",
        ))  # fmt: skip
    sensitive = [f.field for f in m.fields if f.category == "sensitive"]
    if sensitive:
        out.append(Risk(
            "Sensitive information (health, disability or similar) is held.",
            f"Fields: {', '.join(sensitive)}.",
            "Restrict access further than for the rest of the record; check that no group in "
            "a release shares one sensitive value.",
        ))  # fmt: skip
    if m.unique_on_quasi:
        out.append(Risk(
            "Records can be singled out by combining ordinary details.",
            f"{', '.join(m.quasi_identifiers)} together single out "
            f"{m.unique_on_quasi * 100:.1f}% of records.",
            "Generalize these fields before any release and check k-anonymity.",
        ))  # fmt: skip
    if m.without_purpose:
        out.append(Risk(
            "Personal information is held without a stated purpose.",
            "Fields: " + ", ".join(f.field for f in m.without_purpose) + ".",
            "Stop collecting what is not needed, or record why it is.",
        ))  # fmt: skip
    for s in m.shared_purposes:
        out.append(Risk(
            "More personal information may be collected than the purpose needs.",
            f"{', '.join(s['fields'])} all serve: \"{s['purpose']}\".",
            "Check whether each field is needed, or whether one would do.",
        ))  # fmt: skip
    q = i.quality
    if q:
        pi_fields = {f.field for f in m.fields if f.personal_information}
        bad = [r for r in q.failed if not r.error and set(r.columns) & pi_fields]
        if bad:
            out.append(Risk(
                "Inaccurate personal information can lead to wrong decisions about a person.",
                "Quality rules on personal information fall short: "
                + "; ".join(f"{r.id} ({r.failed:,} rows)" for r in bad) + ".",
                "Fix the records at the source and add the checks to data entry.",
            ))  # fmt: skip
    pi_block = i.md.personal_information
    if pi_block and pi_block.shared_with:
        out.append(Risk(
            "Personal information is disclosed outside the program.",
            "Shared with: " + "; ".join(pi_block.shared_with) + ".",
            "Put the authority and conditions for each disclosure in writing (an agreement "
            "with each recipient) and share the least information that serves the purpose.",
        ))  # fmt: skip
    d = i.deid
    if d and d.kanon and not d.kanon.achieved:
        out.append(Risk(
            "The planned release does not meet its k-anonymity target.",
            f"k = {d.kanon.k} was not met within the suppression limit.",
            "Generalize further, drop a quasi-identifier, or do not release.",
        ))  # fmt: skip
    if d:
        uniform = [x for x in d.diversity if x.rows_in_uniform_classes]
        for x in uniform:
            out.append(Risk(
                f"In the planned release, some groups share one value of {x.field}, so "
                "anyone who can place a person in the group learns that value.",
                f"{x.rows_in_uniform_classes:,} rows are in such groups.",
                "Generalize the quasi-identifiers further or suppress those groups.",
            ))  # fmt: skip
    return out


def _table(rows: list[tuple]) -> list[str]:
    return [f"| {' | '.join(str(c).replace('|', '/') for c in r)} |" for r in rows]


def markdown(i: Inputs, today: dt.date | None = None) -> str:
    md, m = i.md, i.minimization
    today = today or dt.date.today()
    p = md.personal_information
    blank = "_To be completed._"
    lines = [
        f"# Privacy impact assessment (draft): {md.title}",
        "",
        "> **A draft, not an assessment, and not legal advice.** govkit filled this in from "
        "the dataset's metadata and from checks it ran on the data. Your privacy office "
        "decides whether a privacy impact assessment is required, what it must contain, and "
        "whether it must go to the Information and Privacy Commissioner. Check every "
        "pre-filled answer and complete every blank.",
        "",
        f"Prepared {today} from `{md.id}` (metadata last modified {md.modified}).",
        "",
        "## 1. The program and the data",
        "",
        "| | |",
        "|---|---|",
    ]
    lines += _table([
        ("Dataset", md.title), ("Description", " ".join(md.description.split())),
        ("Publisher", md.publisher), ("Owner (accountable)", md.roles.owner),
        ("Steward", md.roles.steward), ("Custodian", md.roles.custodian),
        ("Contact", f"{md.contact.name}, {md.contact.email}"),
        ("Classification", f"{md.classification}, {md.access} access"),
        ("Rows reviewed", f"{m.rows:,}"),
    ])  # fmt: skip
    lines += ["", "## 2. Purpose and authority", ""]
    if p:
        lines += [f"**Purpose:** {' '.join(p.purpose.split())}", "",
                  f"**Legal authority, as recorded:** {' '.join(p.legal_authority.split())}",
                  "", f"**PIA status in the metadata:** {p.pia.status}"
                  + (f" ({p.pia.reference})" if p.pia.reference else "")]  # fmt: skip
    else:
        lines.append("The metadata records no purpose or authority for personal information. "
                     + blank)  # fmt: skip
    lines += ["", "Questions for the program:"] + _ask("purpose")

    lines += ["", "## 3. Personal information held", ""]
    held = [f for f in m.fields if f.personal_information]
    if held:
        lines += ["| Field | Kind | Category | Purpose recorded |", "|---|---|---|---|"]
        lines += _table([(f.field, pii.TYPES[f.personal_information][1], f.category,
                          f.purpose or "**none recorded**") for f in held])  # fmt: skip
    else:
        lines.append("No field holds personal information, by the metadata or the scanner.")
    for col, counts in m.text_findings.items():
        kinds = ", ".join(f"{n:,} {t}" for t, n in sorted(counts.items()))
        lines.append(f"\nFree text in `{col}` holds personal information: {kinds}.")

    lines += ["", "## 4. Collecting no more than needed", ""]
    if not held:
        lines.append("Nothing to review.")
    elif m.without_purpose:
        lines.append("Fields with no recorded purpose: "
                     + ", ".join(f.field for f in m.without_purpose) + ".")  # fmt: skip
    else:
        lines.append("Every field of personal information has a recorded purpose.")
    for s in m.shared_purposes:
        lines.append(f'\n{", ".join(s["fields"])} are all kept "{s["purpose"]}": is each needed?')
    if m.unique_on_quasi is not None:
        lines.append(f"\n{', '.join(m.quasi_identifiers)} together single out "
                     f"{m.unique_on_quasi * 100:.1f}% of records.")  # fmt: skip

    lines += ["", "## 5. Use, disclosure and sharing", ""]
    shared = p.shared_with if p else []
    lines.append("Shared with, as recorded: " + ("; ".join(shared) if shared else "no one") + ".")
    lines += _ask("sharing")

    lines += ["", "## 6. Accuracy", ""]
    q = i.quality
    if q:
        lines.append(f"Quality score {q.score} out of 100 from {len(q.rules)} rules, as of "
                     f"{q.as_of}. Rules that fall short:")  # fmt: skip
        lines.append("")
        lines += [f"- {r.id}: {r.failed:,} of {r.applies:,} rows ({r.description})"
                  for r in q.failed if not r.error] or ["- none"]  # fmt: skip
    else:
        lines.append("No quality rules are recorded for this dataset. " + blank)
    lines += _ask("accuracy")

    lines += ["", "## 7. Safeguards", ""]
    lines.append(f"Classified {md.classification}; the custodian is {md.roles.custodian}.")
    lines += _ask("safeguards")

    lines += ["", "## 8. Retention and disposal", "",
              f"{md.retention.period}, under {md.retention.schedule}; then "
              f"{md.retention.disposition}."]  # fmt: skip
    lines += _ask("retention")

    lines += ["", "## 9. De-identified release", ""]
    d = i.deid
    if d and d.kanon:
        k = d.kanon
        lines += [f"Planned release: {' '.join(d.purpose.split())}", "",
                  f"k-anonymity with k = {k.k} on {', '.join(k.quasi_identifiers)}: "
                  f"{'met' if k.achieved else 'not met'}; {k.suppressed_rows:,} records "
                  f"({k.suppressed_share * 100:.1f}%) suppressed; {d.rows_out:,} of "
                  f"{d.rows_in:,} rows released. Direct identifiers left after the plan: "
                  + (", ".join(d.rescan.get("direct_identifier_columns", [])) or "none")
                  + "."]  # fmt: skip
    elif d:
        lines.append("A plan is recorded but names no quasi-identifiers to check.")
    else:
        lines.append("No de-identification plan is recorded for this dataset.")
    lines += [f"\n{s}" for s in i.skipped]

    lines += ["", "## 10. Risks and mitigations", ""]
    found = risks(i)
    if found:
        lines += ["Found by the checks above. Rate each and name an owner.", "",
                  "| # | Risk | Evidence | Suggested mitigation | Likelihood | Impact | Owner |",
                  "|---|---|---|---|---|---|---|"]  # fmt: skip
        lines += _table([(n, r.risk, r.evidence, r.mitigation, "", "", "")
                         for n, r in enumerate(found, 1)])  # fmt: skip
    else:
        lines.append("The checks found no privacy risks to list. Add any the program knows of.")

    lines += ["", "## 11. Sign-off", "", "| Role | Name | Decision | Date |",
              "|---|---|---|---|", "| Program owner | | | |", "| Privacy office | | | |",
              "| Information security | | | |"]  # fmt: skip
    lines += ["", "## References", ""]
    lines += [f"- [{title}]({url})" for title, url in REFERENCES]
    return "\n".join(lines) + "\n"


def write(i: Inputs, out_dir: str | Path, today: dt.date | None = None) -> Path:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{i.md.id}.pia-draft.md"
    path.write_text(markdown(i, today), encoding="utf-8", newline="\n")
    return path
