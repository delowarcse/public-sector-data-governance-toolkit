"""Compute every number the README and docs/results.md quote, and write docs/results.md.

    govkit download                      # the full open datasets (optional)
    python scripts/results.py --out docs/results.md [--perf]

Everything runs on this computer: the scanner and the checks on open data
in data/raw (the samples in data/sample stand in when the full files are not
downloaded), and on synthetic data generated with fixed seeds. --perf adds
timings, which depend on the computer.
"""

from __future__ import annotations

import argparse
import datetime as dt
import platform
import tempfile
import time
from pathlib import Path

import pandas as pd

from govkit import __version__, deid, pii, project, quality, run, synth
from govkit.io import read_table
from govkit.metadata import load as load_metadata

ROOT = Path(__file__).resolve().parents[1]
SEEDS = [2026, 2027, 2028, 2029, 2030]
OPEN = {
    "school_enrolment": "school_enrolment.yaml",
    "authority_enrolment": "authority_enrolment.yaml",
    "child_care": "child_care.yaml",
}


FP_INTRO = (
    "The three open datasets describe schools, school authorities and licensed child care "
    "programs: nothing in them is personal information about an individual, so every flag is "
    "a false positive. Reviewed columns are those the demo metadata marks "
    "`personal_information: none` after review; the scanner leaves them out once marked."
)
FP_NOTE = (
    "The flags in the school file are school names that contain a person's name, such as "
    "{examples}. The child care columns are the business addresses, postal codes and phone "
    "numbers of licensed programs: the right kind of value, but not about a person. The "
    "scanner's rules for organization names (a capitalized name followed by School, Centre, "
    "Society and similar words is not a person) were tuned while looking at these files, so "
    "the rates above are optimistic for other data."
)


def table(header: list[str], rows: list[list]) -> list[str]:
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return out + [""]


def pct(x: float, digits: int = 2) -> str:
    return f"{x * 100:.{digits}f}%"


def scanner_recall() -> list[str]:
    lines = ["## Personal information scanner", "",
             "### Recall on synthetic data", "",
             "Each seed generates 2,500 synthetic student records with personal information "
             "in 12 whole columns and planted inside free-text case notes at known positions. "
             "A planted item counts as found when the scanner reports the same type over an "
             "overlapping span.", ""]  # fmt: skip
    rows, by_type = [], {}
    for seed in SEEDS:
        df, truth = synth.generate(seed=seed)
        result = pii.scan_frame(df, f"seed {seed}")
        e = pii.evaluate(result, truth, synth.PII_COLUMNS)
        rows.append([seed, f"{e['columns_found']} of {e['columns_planted']}",
                     f"{e['text_planted']:,}", f"{e['text_found']:,}", pct(e["text_recall"], 1),
                     e["text_false_positives"], len(e["extra_columns_flagged"])])  # fmt: skip
        for t, s in e["text_by_type"].items():
            agg = by_type.setdefault(t, [0, 0])
            agg[0] += s["planted"]
            agg[1] += s["found"]
    lines += table(["Seed", "Columns found", "Items planted in notes", "Found", "Recall",
                    "Flagged but not planted", "Other columns flagged"], rows)  # fmt: skip
    lines += ["By type, all five seeds together:", ""]
    lines += table(["Type", "Planted", "Found"],
                   [[t, f"{p:,}", f"{f:,}"] for t, (p, f) in sorted(by_type.items())])  # fmt: skip
    return lines


def _open_file(key: str) -> tuple[Path, str]:
    raw = ROOT / "data" / "raw" / f"{key}.csv"
    if raw.exists():
        return raw, "full file"
    return ROOT / "data" / "sample" / f"{key}.csv", "sample"


def scanner_false_positives() -> list[str]:
    lines = ["### Flags on open data that holds no personal information", "", FP_INTRO, ""]
    rows, examples = [], []
    for key, md_file in OPEN.items():
        path, kind = _open_file(key)
        df = read_table(path).frame
        md = load_metadata(ROOT / "examples" / "demo" / "metadata" / md_file)
        reviewed = [f.name for f in md.fields if f.personal_information == "none"]
        raw = pii.scan_frame(df, path.name)
        after = pii.scan_frame(df, path.name, allow=reviewed)
        flagged = [f"{c.column} ({c.pii_type})" for c in raw.columns if c.pii_type]
        examples += sorted({str(df.at[df.index[f.row], f.column]).strip() for f in raw.findings})
        rows.append([f"{key} ({kind})", f"{len(df):,}", f"{raw.cells:,}",
                     ", ".join(flagged) or "none", f"{raw.flagged_cells():,}",
                     pct(raw.flagged_cells() / raw.cells), len(raw.findings),
                     f"{after.flagged_cells():,}"])  # fmt: skip
    lines += table(["Dataset", "Rows", "Filled cells", "Columns flagged", "Flagged cells",
                    "Share", "Items flagged in text", "Flagged after review"], rows)  # fmt: skip
    lines += [FP_NOTE.format(examples="; ".join(f'"{x}"' for x in examples[:4])), ""]
    return lines


def metadata_results(r: run.RunResult) -> list[str]:
    lines = ["## Metadata", "", f"The demo's four metadata files, checked as of {r.today}:", ""]
    rows = []
    for v in r.validations:
        checks = "; ".join(f"{c.code} {c.where}" for c in v.checks) or "-"
        rows.append([v.metadata.id, "pass" if v.ok else "FAIL", len(v.errors), len(v.warnings),
                     checks])  # fmt: skip
    lines += table(["Dataset", "Result", "Errors", "Warnings", "Checks raised"], rows)
    return lines


def quality_results(r: run.RunResult, title: str) -> list[str]:
    lines = [f"### {title}", ""]
    rows = []
    for rec in r.records:
        q = rec.quality
        short = "; ".join(f"{x.id} ({x.failed:,} of {x.applies:,})" for x in q.failed) or "-"
        rows.append([rec.md.id, f"{q.rows:,}", len(q.rules), q.score, short])
    lines += table(["Dataset", "Rows", "Rules", "Score", "Rules short of their threshold"], rows)
    return lines


def rule_counts(r: run.RunResult) -> list[str]:
    rules = [x for rec in r.records for x in rec.quality.rules]
    derived = sum(1 for x in rules if x.source == "metadata")
    kinds = sorted({x.check for x in rules})
    return ["### Rules", "",
            f"The demo runs {len(rules)} rules on its four datasets: {len(rules) - derived} "
            f"written in rules files and {derived} derived from what the metadata declares "
            f"(required, type, allowed values, unique). They use {len(kinds)} of the "
            f"{len(quality.NEEDS)} kinds of check: {', '.join(kinds)}.", ""]  # fmt: skip


def planted_defects(r: run.RunResult) -> list[str]:
    rec = next(x for x in r.records if x.md.id == "student-services-synthetic")
    df, _ = synth.generate()
    planted = df.attrs["defects"]
    by_id = {x.id: x for x in rec.quality.rules}
    caught = {
        "postal_code_missing": "postal_code.filled",
        "postal_code_malformed": "postal-code-format",
        "service_type_capitalization": "service_type.allowed",
        "birth_date_in_future": "birth-date-not-future",
        "service_end_before_start": "end-after-start",
        "closed_without_end": "closed-has-end-date",
    }
    rows = []
    for kind, rule_id in caught.items():
        exact = by_id[rule_id].failing_rows == planted[kind]
        rows.append([kind, len(planted[kind]), rule_id, by_id[rule_id].failed,
                     "yes" if exact else "no"])  # fmt: skip
    repeated = planted["record_id_repeated"]
    both = sorted(repeated + [x - 1 for x in repeated])
    unique = by_id["record_id.unique"]
    rows.append(["record_id_repeated", len(repeated), "record_id.unique", unique.failed,
                 "yes" if unique.failing_rows == both else "no"])  # fmt: skip
    lines = ["### Planted quality problems in the synthetic data", "",
             "The generator plants seven kinds of problem in known rows. Each is caught by "
             "exactly the rows planted (a repeated id flags both copies):", ""]  # fmt: skip
    return lines + table(["Problem", "Rows planted", "Rule", "Rows failing", "Same rows"], rows)


def privacy_results(r: run.RunResult) -> list[str]:
    rec = next(x for x in r.records if x.md.id == "student-services-synthetic")
    m, d = rec.minimization, rec.deid
    k = d.kanon
    plan = deid.load_plan(Path(rec.validation.path).parents[1] / rec.md.deidentification[3:])
    held = [f for f in m.fields if f.personal_information]
    lines = ["## Privacy review and de-identification (synthetic records)", "",
             f"- {len(held)} of {len(m.fields)} fields hold personal information; "
             f"{len(m.without_purpose)} lack a recorded purpose.",
             f"- {', '.join(m.quasi_identifiers)} together single out "
             f"{pct(m.unique_on_quasi, 1)} of the {m.rows:,} records before de-identification.",
             f"- The demo plan (k = {k.k}, at most {pct(plan.max_suppression, 0)} suppressed) "
             f"{'met' if k.achieved else 'did not meet'} k: the search generalized "
             f"{'; '.join(k.steps) or 'nothing beyond the plan'}, ending at "
             + ", ".join(f"{q} {lv}" for q, lv in k.levels.items())
             + f". {k.suppressed_rows:,} records ({pct(k.suppressed_share, 1)}) were suppressed; "
             f"{k.classes:,} groups remain, the smallest with {k.smallest_class} records and "
             f"the average with {k.average_class}. Precision kept: {pct(k.precision, 0)}.",
             ]  # fmt: skip
    for dv in d.diversity:
        lines.append(f"- {dv.rows_in_uniform_classes:,} released rows sit in groups where every "
                     f"record has the same {dv.field} (fewest distinct values in a group: "
                     f"{dv.smallest_l}).")  # fmt: skip
    left = d.rescan.get("direct_identifier_columns", [])
    lines.append(f"- Rescan of the release: direct identifiers left: {', '.join(left) or 'none'}; "
                 f"personal information found in the redacted notes: "
                 f"{sum(d.rescan.get('items_in_text', {}).values())} items.")  # fmt: skip
    return lines + [""]


def performance(demo: Path) -> list[str]:
    lines = ["## Speed", "", f"On {platform.processor() or platform.machine()}, "
             f"{platform.system()} {platform.release()}, Python {platform.python_version()}. "
             "Timings vary by computer; they show the scale, not a benchmark.", ""]  # fmt: skip
    rows = []
    big, _ = synth.generate(rows=50_000, seed=2026)
    pii.clear_cache()  # time a fresh scan, not one kept from the tables above
    t = time.perf_counter()
    pii.scan_frame(big, "big")
    rows.append(["Scan 50,000 synthetic records (25 columns, with notes)",
                 f"{time.perf_counter() - t:.1f} s"])  # fmt: skip
    md_path = demo / "metadata" / "student_services.yaml"
    t = time.perf_counter()
    quality.run_for_metadata(md_path, frame=big)
    rows.append(["Quality rules on the same 50,000 records", f"{time.perf_counter() - t:.1f} s"])
    plan = deid.load_plan(demo / "deid" / "student_services.yaml")
    t = time.perf_counter()
    deid.apply(big, plan, load_metadata(md_path), base=demo / "deid", key=b"k" * 32)
    rows.append(["De-identify the same 50,000 records", f"{time.perf_counter() - t:.1f} s"])
    path, kind = _open_file("child_care")
    df = read_table(path).frame
    pii.clear_cache()  # time a fresh scan, not one kept from the tables above
    t = time.perf_counter()
    pii.scan_frame(df, path.name)
    rows.append([f"Scan the child care {kind} ({len(df):,} rows)",
                 f"{time.perf_counter() - t:.1f} s"])  # fmt: skip
    return lines + table(["Task", "Time"], rows)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, help="write the Markdown here (default: print it)")
    ap.add_argument("--perf", action="store_true", help="add timings")
    args = ap.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        demo_run = project.demo(Path(tmp) / "demo")
        full = None
        if (ROOT / "data" / "raw" / "child_care.csv").exists():
            full = run.run(ROOT / "examples" / "full" / "govkit.yaml", out=Path(tmp) / "full")
        command = "python scripts/results.py --out docs/results.md" + (" --perf" * args.perf)
        intro = (
            f"Every number on this page was computed by `{command}` with govkit {__version__} "
            f"on {dt.date.today()}. Checks that depend on the date are judged as of "
            f"{demo_run.today}, the date pinned in the demo's run file."
        )
        lines = ["# Results", "", intro, ""]
        lines += scanner_recall() + scanner_false_positives() + metadata_results(demo_run)
        lines += ["## Data quality", ""] + quality_results(demo_run, "Demo catalogue (samples)")
        if full is not None:
            lines += quality_results(full, "Full open datasets")
        lines += planted_defects(demo_run) + rule_counts(demo_run) + privacy_results(demo_run)
        if args.perf:
            lines += performance(Path(tmp) / "demo")
    text = "\n".join(lines).rstrip() + "\n"
    if args.out:
        args.out.write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {args.out}")
    else:
        print(text)


if __name__ == "__main__":
    pd.set_option("display.width", 200)
    main()
