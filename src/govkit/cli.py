"""govkit: data governance checks for CSV, Excel, Parquet and database tables."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from govkit import __version__
from govkit.io import DataError

FAIL_LEVELS = {"none": 99, "direct": 3, "sensitive": 2, "quasi": 1, "any": 1}


def _cmd_download(args) -> int:
    from govkit import opendata

    keys = args.dataset or list(opendata.DATASETS)
    if args.file and len(keys) != 1:
        raise ValueError("--file is for one dataset: name it with --dataset")
    for key in keys:
        opendata.dataset(key)
    for key in keys:
        print(f"Downloading {key}: {opendata.DATASETS[key].title}", flush=True)
        path = opendata.download(key, args.out, refresh=args.refresh, files=args.file)
        print(f"  wrote {path}")
    return 0


def _cmd_synth(args) -> int:
    from govkit import synth

    paths = synth.write(args.out, rows=args.rows, seed=args.seed)
    meta = json.loads(paths[2].read_text(encoding="utf-8"))
    print(f"Wrote {args.rows:,} synthetic student services records (seed {args.seed}) with "
          f"{len(meta['pii_columns'])} columns of personal information and "
          f"{meta['planted_in_text']:,} items planted in the case notes:")  # fmt: skip
    for p in paths:
        print(f"  {p}")
    return 0


def _load_truth(path: str):
    import pandas as pd

    meta_path = Path(path)
    if meta_path.suffix != ".json":
        raise ValueError("--truth takes the truth .json file that `govkit synth` writes")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    rows = pd.read_csv(meta_path.with_suffix(".csv"), dtype={"value": str})
    return rows, meta["pii_columns"]


def _cmd_pii_scan(args) -> int:
    from govkit import pii
    from govkit.io import read_table

    if args.truth and len(args.paths) > 1:
        raise ValueError("--truth scores one table: give one path with it")
    tables = [read_table(p, sheet=args.sheet, table=args.table) for p in args.paths]
    allow = args.allow or []
    unknown = [c for c in allow if not any(c in t.frame.columns for t in tables)]
    if unknown:
        raise ValueError(f"--allow names columns that are not in the table: {', '.join(unknown)}")
    failed = []
    for table in tables:
        worst = _scan_one(pii, table, [c for c in allow if c in table.frame.columns], args)
        if worst:
            failed.append(f"{worst} personal information in {table.label}")
    if failed:
        sys.stdout.flush()
        print(f"FAIL: found {'; '.join(failed)} (--fail-on {args.fail_on}). Remove it, or "
              "mark columns you have reviewed with --allow.", file=sys.stderr)  # fmt: skip
        return 1
    return 0


def _scan_one(pii, table, allow: list[str], args) -> str | None:
    """Scan one table and print what was found; the worst kind found, if it breaks the gate."""
    result = pii.scan_frame(table.frame, table.label, allow=allow)
    evaluation = None
    if args.truth:
        truth_rows, truth_columns = _load_truth(args.truth)
        evaluation = pii.evaluate(result, truth_rows, truth_columns)
    s = result.summary()
    print(f"Scanned {table.label}: {s['rows']:,} rows, {s['columns']} columns, "
          f"{s['cells']:,} filled cells, on this computer: nothing was sent anywhere.")  # fmt: skip
    flagged = [c for c in result.columns if c.pii_type]
    print(f"Columns with personal information: {len(flagged)}")
    for c in flagged:
        note = "  [allowed]" if c.column in result.allowed else ""
        print(f"  {c.column:<28} {c.pii_type:<15} {c.category:<9} {c.evidence}{note}")
    groups = pii._text_table(result)
    print(f"Personal information inside other columns: {sum(g['items'] for g in groups):,} items")
    for g in groups:
        note = "  [allowed]" if g["column"] in result.allowed else ""
        print(f"  {g['column']:<28} {g['pii_type']:<15} {g['items']:,} in {g['rows']:,} rows{note}")
    print(f"Flagged cells: {s['flagged_cells']:,} of {s['cells']:,} "
          f"({s['flagged_share'] * 100:.2f}%)")  # fmt: skip
    if evaluation:
        e = evaluation
        print(f"Against the truth: {e['columns_found']} of {e['columns_planted']} columns; "
              f"{e['text_found']:,} of {e['text_planted']:,} items in text "
              f"(recall {e['text_recall'] * 100:.1f}%); {e['text_false_positives']:,} flagged "
              "that were not planted")  # fmt: skip
    if not args.no_report:
        paths = pii.write_report(result, args.out, evaluation)
        print("Reports: " + ", ".join(str(p) for p in paths))
    worst = s["worst_category"]
    return worst if worst and pii.CATEGORY_RANK[worst] >= FAIL_LEVELS[args.fail_on] else None


def _today(text: str | None):
    import datetime as dt

    if not text:
        return None
    try:
        return dt.date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"--today takes a date as YYYY-MM-DD, not {text!r}") from None


def _cmd_validate_metadata(args) -> int:
    from govkit import metadata

    files = metadata.find_files(args.paths)
    if not files:
        raise ValueError("no .yaml or .yml metadata files found in " + ", ".join(args.paths))
    results = metadata.validate_many(files, today=_today(args.today),
                                     read_data=not args.metadata_only)  # fmt: skip
    for r in results:
        status = "pass" if r.ok else "FAIL"
        print(f"{status}  {r.path}: {len(r.errors)} errors, {len(r.warnings)} warnings")
        for c in r.checks:
            where = f" {c.where}:" if c.where else ""
            print(f"      {c.code} {c.severity}{where} {c.message}")
    if not args.no_report:
        paths = metadata.write_report(results, args.out)
        print("Reports: " + ", ".join(str(p) for p in paths))
    failed = [r for r in results if r.errors or (args.strict and r.warnings)]
    if failed:
        sys.stdout.flush()
        print(f"FAIL: {len(failed)} of {len(results)} metadata files have "
              f"{'errors or warnings' if args.strict else 'errors'}", file=sys.stderr)  # fmt: skip
        return 1
    return 0


def _cmd_schema(args) -> int:
    from govkit import metadata

    text = json.dumps(metadata.json_schema(), indent=2) + "\n"
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text, encoding="utf-8", newline="\n")
        print(f"Wrote the metadata JSON Schema to {args.out}")
    else:
        sys.stdout.write(text)
    return 0


def _source_table(args):
    """The table to work on, and its metadata when the path is a metadata file."""
    from govkit import metadata
    from govkit.io import read_table

    path = Path(args.path)
    md = None
    if path.suffix in (".yaml", ".yml"):
        md = metadata.load(path)
        if not md.distribution.path:
            raise ValueError(f"{path} has no distribution.path, so there is no data to read")
        data = path.parent / md.distribution.path
        table = read_table(data, sheet=md.distribution.sheet, table=md.distribution.table)
    else:
        table = read_table(path, sheet=args.sheet, table=args.table)
        if getattr(args, "metadata", None):
            md = metadata.load(args.metadata)
    return table, md


def _cmd_dictionary(args) -> int:
    from govkit import dictionary

    table, md = _source_table(args)
    d = dictionary.build(table.frame, md, title=table.label)
    stem = md.id if md else Path(table.path).stem
    paths = dictionary.write(d, args.out, stem)
    kind = "Draft data dictionary" if d.draft else "Data dictionary"
    print(f"{kind} for {d.title}: {len(d.entries)} fields, {d.rows:,} rows")
    print("Wrote " + ", ".join(str(p) for p in paths))
    if args.draft_metadata:
        out = Path(args.draft_metadata)
        if out.exists():
            raise ValueError(f"{out} exists; give another name, or delete it first")
        out.parent.mkdir(parents=True, exist_ok=True)
        data = Path(table.path).resolve()
        try:
            rel = Path(os.path.relpath(data, out.parent.resolve()))
        except ValueError:  # on another drive, so only an absolute path reaches it
            rel = data
        ident = "".join(c if c.isalnum() else "-" for c in Path(table.path).stem.lower())
        out.write_text(dictionary.draft_metadata(d, rel.as_posix(), ident.strip("-")),
                       encoding="utf-8", newline="\n")  # fmt: skip
        print(f"Wrote a metadata draft to fill in: {out}")
    return 0


def _cmd_quality(args) -> int:
    from govkit import quality
    from govkit.io import read_table

    path = Path(args.path)
    as_of = _today(args.as_of)
    if path.suffix in (".yaml", ".yml"):
        q = quality.run_for_metadata(path, args.rules, as_of)
    else:
        if not args.rules:
            raise ValueError("a data file needs --rules; or pass its metadata file instead")
        rf = quality.load_rules(args.rules)
        table = read_table(path, sheet=args.sheet, table=args.table)
        q = quality.run(table.frame, rf.rules, None, as_of or rf.as_of, Path(args.rules).parent,
                        label=table.label)  # fmt: skip
    paths = quality.write_report(q, args.out)
    print(f"Quality of {q.title}: {q.score} out of 100 from {len(q.rules)} rules "
          f"on {q.rows:,} rows (as of {q.as_of})")  # fmt: skip
    for d, score in q.dimensions.items():
        print(f"  {d:<13} {score:6.2f}")
    for r in q.failed:
        why = f"could not run: {r.error}" if r.error else f"{r.failed:,} of {r.applies:,} rows fail"
        print(f"  {'warn' if r.severity == 'warning' else 'FAIL'} {r.id}: {why}")
    print("Reports: " + ", ".join(str(p) for p in paths))
    if args.fail_under is not None and (q.score is None or q.score < args.fail_under):
        sys.stdout.flush()
        print(f"FAIL: the score {q.score} is under {args.fail_under}", file=sys.stderr)
        return 1
    return 0


def _cmd_minimize(args) -> int:
    from govkit import minimize

    table, md = _source_table(args)
    m = minimize.review(table.frame, md, label=table.label)
    paths = minimize.write(m, args.out)
    held = [f for f in m.fields if f.personal_information]
    print(f"{m.title}: {len(held)} of {len(m.fields)} fields hold personal information; "
          f"{len(m.without_purpose)} have no recorded purpose")  # fmt: skip
    for f in m.without_purpose:
        print(f"  no purpose: {f.field} ({f.personal_information})")
    if m.unique_on_quasi is not None:
        print(f"  {', '.join(m.quasi_identifiers)} single out "
              f"{m.unique_on_quasi * 100:.1f}% of records")  # fmt: skip
    print("Reports: " + ", ".join(str(p) for p in paths))
    return 0


def _cmd_deidentify(args) -> int:
    from govkit import deid

    table, md = _source_table(args)
    plan_path = Path(args.plan) if args.plan else None
    if plan_path is None:
        if not (md and md.deidentification):
            raise ValueError("give a plan with --plan, or name one in the metadata's "
                             "deidentification field")  # fmt: skip
        plan_path = Path(args.path).parent / md.deidentification
    plan = deid.load_plan(plan_path)
    out, r = deid.apply(table.frame, plan, md, base=plan_path.parent, label=Path(table.path).stem)
    k = r.kanon
    ok = k is None or k.achieved
    paths = deid.write(out, r, args.out, include_data=ok)
    print(f"De-identified {r.dataset}: {r.rows_in:,} rows in, {r.rows_out:,} rows out")
    if k:
        result = "met" if k.achieved else "NOT met"
        print(f"  k-anonymity with k = {k.k}: {result}; {k.suppressed_rows:,} records "
              f"suppressed; smallest group {k.smallest_class}")  # fmt: skip
    left = r.rescan.get("direct_identifier_columns", [])
    print("  direct identifiers left: " + (", ".join(left) if left else "none"))
    print("Wrote " + ", ".join(str(p) for p in paths))
    if not ok:
        print(
            "FAIL: k-anonymity was not met, so no data file was written; generalize further, "
            "drop a quasi-identifier, or raise max_suppression",
            file=sys.stderr,
        )
        return 1
    return 0


def _cmd_keygen(args) -> int:
    from govkit import deid

    path = deid.make_key(args.path)
    print(f"Wrote a new pseudonym key to {path}. Keep it with the data custodian and out of "
          "version control: anyone with it can link pseudonyms back to people.")  # fmt: skip
    return 0


def _cmd_pia_draft(args) -> int:
    from govkit import pia

    inputs = pia.gather(args.metadata)
    path = pia.write(inputs, args.out, _today(args.today))
    found = pia.risks(inputs)
    print(f"Draft privacy impact assessment for {inputs.md.title}: {len(found)} risks found "
          "by the checks")  # fmt: skip
    for s in inputs.skipped:
        print(f"  note: {s}")
    print(f"Wrote {path}. It is a draft for your privacy office, not an assessment.")
    return 0


def _report_run(r) -> int:
    from govkit import run

    print(run.summary_markdown(r).rstrip())
    if not r.ok:
        sys.stdout.flush()
        print(f"FAIL: {len(r.failures)} gate(s) failed; see {r.out / 'summary.md'}",
              file=sys.stderr)  # fmt: skip
        return 1
    return 0


def _cmd_run(args) -> int:
    from govkit import run

    return _report_run(run.run(args.config, out=args.out, today=_today(args.today)))


def _cmd_init(args) -> int:
    from govkit import project

    files = project.init(args.folder)
    print(f"Created a govkit project in {args.folder} ({len(files)} files). Next:")
    print(f"  cd {args.folder}")
    print("  govkit run")
    print("Then open outputs/catalogue/index.html, and read README.md to add your own data.")
    return 0


def _cmd_demo(args) -> int:
    from govkit import project

    print(f"Laying out the demo in {args.out}: four datasets, synthetic data and a new key...")
    return _report_run(project.demo(args.out))


def _cmd_app(args) -> int:
    import subprocess

    try:
        import streamlit  # noqa: F401
    except ImportError:
        raise RuntimeError('the web app needs Streamlit: pip install "public-sector-data-'
                           'governance-toolkit[app]"') from None  # fmt: skip
    script = Path(__file__).parent / "web" / "streamlit_app.py"
    # Streamlit listens on every network interface unless told otherwise; uploads
    # should stay on this computer unless the user chooses an address. It also
    # sends usage statistics by default, and its config file is only read from
    # the folder it starts in, so the setting goes on the command line.
    cmd = [sys.executable, "-m", "streamlit", "run", str(script), "--server.port", str(args.port),
           "--server.address", args.address, "--browser.gatherUsageStats", "false",
           "--client.toolbarMode", "minimal"]  # fmt: skip
    if args.headless:
        cmd += ["--server.headless", "true"]
    return subprocess.call(cmd)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="govkit", description=__doc__)
    p.add_argument("--version", action="version", version=f"govkit {__version__}")
    sub = p.add_subparsers(dest="command", required=True, metavar="command")

    d = sub.add_parser("download", help="fetch the open datasets the full demo uses")
    d.add_argument("--dataset", action="append", help="one dataset key (repeatable)")
    d.add_argument("--out", default="data/raw", help="folder for the files (default: data/raw)")
    d.add_argument("--refresh", action="store_true", help="download again even if saved")
    d.add_argument("--file", action="append", help="use a file saved by hand (repeatable)")
    d.set_defaults(func=_cmd_download)

    s = sub.add_parser("synth", help="generate the synthetic student services data")
    s.add_argument("--out", default="data/synthetic", help="folder for the data and its truth")
    s.add_argument("--rows", type=int, default=2500, help="records to make (default: 2500)")
    s.add_argument("--seed", type=int, default=2026,
                   help="the same seed makes the same records (default: 2026)")  # fmt: skip
    s.set_defaults(func=_cmd_synth)

    ps = sub.add_parser("pii-scan", help="find personal information in tables")
    ps.add_argument("paths", nargs="+", metavar="path",
                    help="CSV, TSV, Excel, Parquet, DuckDB or SQLite files")  # fmt: skip
    ps.add_argument("--sheet", help="Excel sheet name (default: the first sheet)")
    ps.add_argument("--table", help="table name inside a DuckDB or SQLite file")
    ps.add_argument("--out", default="outputs/pii", help="folder for the reports")
    ps.add_argument("--no-report", action="store_true", help="print the findings only")
    ps.add_argument("--allow", action="append", metavar="COLUMN",
                    help="a column reviewed and cleared for release (repeatable)")  # fmt: skip
    ps.add_argument(
        "--fail-on",
        choices=list(FAIL_LEVELS),
        default="none",
        help="exit with status 1 if this kind of personal information is found",
    )
    ps.add_argument("--truth", help="score the scan against a synthetic truth .json file")
    ps.set_defaults(func=_cmd_pii_scan)

    vm = sub.add_parser("validate-metadata", help="check metadata files against the standard")
    vm.add_argument("paths", nargs="+", help="metadata files, or folders of them")
    vm.add_argument("--out", default="outputs/metadata", help="folder for the reports")
    vm.add_argument("--strict", action="store_true", help="fail on warnings too")
    vm.add_argument("--today", help="check dates as of this day (YYYY-MM-DD)")
    vm.add_argument("--no-report", action="store_true", help="print the checks only")
    vm.add_argument("--metadata-only", action="store_true",
                    help="check the metadata without reading the data it describes")  # fmt: skip
    vm.set_defaults(func=_cmd_validate_metadata)

    sc = sub.add_parser("schema", help="write the metadata standard as a JSON Schema")
    sc.add_argument("--out", help="file to write (default: print it)")
    sc.set_defaults(func=_cmd_schema)

    dc = sub.add_parser("dictionary", help="build a data dictionary from a table")
    dc.add_argument("path", help="a metadata file, or a data file")
    dc.add_argument("--sheet", help="Excel sheet name (default: the first sheet)")
    dc.add_argument("--table", help="table name inside a DuckDB or SQLite file")
    dc.add_argument("--metadata", help="a metadata file whose descriptions to merge in")
    dc.add_argument("--out", default="outputs/dictionary", help="folder for the dictionary")
    dc.add_argument("--draft-metadata", metavar="FILE",
                    help="also write a metadata file to fill in")  # fmt: skip
    dc.set_defaults(func=_cmd_dictionary)

    qu = sub.add_parser("quality", help="run data quality rules and score the data")
    qu.add_argument("path", help="a metadata file (its rules and data), or a data file")
    qu.add_argument("--rules", help="a rules file (default: the one the metadata names)")
    qu.add_argument("--sheet", help="Excel sheet name (default: the first sheet)")
    qu.add_argument("--table", help="table name inside a DuckDB or SQLite file")
    qu.add_argument("--as-of", help="judge dates as of this day (default: the data's date)")
    qu.add_argument("--out", default="outputs/quality", help="folder for the reports")
    qu.add_argument("--fail-under", type=float, metavar="SCORE",
                    help="exit with status 1 if the overall score is below this")  # fmt: skip
    qu.set_defaults(func=_cmd_quality)

    mi = sub.add_parser("minimize", help="review which personal information is held and why")
    mi.add_argument("path", help="a metadata file, or a data file")
    mi.add_argument("--sheet", help="Excel sheet name (default: the first sheet)")
    mi.add_argument("--table", help="table name inside a DuckDB or SQLite file")
    mi.add_argument("--metadata", help="the data file's metadata, for purposes and reviews")
    mi.add_argument("--out", default="outputs/privacy", help="folder for the reports")
    mi.set_defaults(func=_cmd_minimize)

    de = sub.add_parser("deidentify", help="apply a de-identification plan and check k")
    de.add_argument("path", help="a metadata file, or a data file")
    de.add_argument("--plan", help="the plan (default: the one the metadata names)")
    de.add_argument("--sheet", help="Excel sheet name (default: the first sheet)")
    de.add_argument("--table", help="table name inside a DuckDB or SQLite file")
    de.add_argument("--metadata", help="the data file's metadata (types, formats)")
    de.add_argument("--out", default="outputs/deidentified", help="folder for the output")
    de.set_defaults(func=_cmd_deidentify)

    kg = sub.add_parser("keygen", help="create the secret key for pseudonyms")
    kg.add_argument("path", help="where to write the key; keep it out of version control")
    kg.set_defaults(func=_cmd_keygen)

    pd_ = sub.add_parser("pia-draft", help="draft a privacy impact assessment worksheet")
    pd_.add_argument("metadata", help="the dataset's metadata file")
    pd_.add_argument("--out", default="outputs/pia", help="folder for the draft")
    pd_.add_argument("--today", help="date the draft as this day (YYYY-MM-DD)")
    pd_.set_defaults(func=_cmd_pia_draft)

    ru = sub.add_parser("run", help="every check on every dataset in a config, then the catalogue")
    ru.add_argument("--config", default="govkit.yaml", help="the run file (default: govkit.yaml)")
    ru.add_argument("--out", help="folder for everything (default: the config's out)")
    ru.add_argument("--today", help="check dates as of this day (default: the config's today)")
    ru.set_defaults(func=_cmd_run)

    it = sub.add_parser("init", help="start a project: a working example and blank templates")
    it.add_argument("folder", nargs="?", default="my-catalogue",
                    help="a new or empty folder (default: my-catalogue)")  # fmt: skip
    it.set_defaults(func=_cmd_init)

    dm = sub.add_parser("demo", help="lay out the demo catalogue and run everything on it")
    dm.add_argument("--out", default="govkit-demo", help="folder for the demo")
    dm.set_defaults(func=_cmd_demo)

    ap = sub.add_parser("app", help="open the web app (needs the app extra)")
    ap.add_argument("--port", type=int, default=8501, help="the local port (default: 8501)")
    ap.add_argument("--address", default="127.0.0.1",
                    help="where to listen (default: this computer only; "
                         "0.0.0.0 in a container)")  # fmt: skip
    ap.add_argument("--headless", action="store_true", help="do not open a browser")
    ap.set_defaults(func=_cmd_app)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (DataError, ValueError, KeyError, FileNotFoundError, RuntimeError) as exc:
        # MetadataError and RulesError are ValueErrors with messages written for people.
        msg = exc.args[0] if isinstance(exc, KeyError) and exc.args else exc
        print(f"error: {msg}", file=sys.stderr)
        return 2
