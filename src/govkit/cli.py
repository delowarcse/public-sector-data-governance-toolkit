"""govkit: data governance checks for CSV, Excel, Parquet and database tables."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from govkit import __version__
from govkit.io import DataError

FAIL_LEVELS = {"none": 99, "direct": 3, "sensitive": 2, "quasi": 1, "any": 1}


def _add_source(p: argparse.ArgumentParser) -> None:
    p.add_argument("path", help="a CSV, TSV, Excel, Parquet, DuckDB or SQLite file")
    p.add_argument("--sheet", help="Excel sheet name (default: the first sheet)")
    p.add_argument("--table", help="table name inside a DuckDB or SQLite file")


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

    table = read_table(args.path, sheet=args.sheet, table=args.table)
    unknown = [c for c in args.allow or [] if c not in table.frame.columns]
    if unknown:
        raise ValueError(f"--allow names columns that are not in the table: {', '.join(unknown)}")
    result = pii.scan_frame(table.frame, table.label, allow=args.allow)
    evaluation = None
    if args.truth:
        truth_rows, truth_columns = _load_truth(args.truth)
        evaluation = pii.evaluate(result, truth_rows, truth_columns)
    paths = pii.write_report(result, args.out, evaluation)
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
    print("Reports: " + ", ".join(str(p) for p in paths))
    worst = s["worst_category"]
    if worst and pii.CATEGORY_RANK[worst] >= FAIL_LEVELS[args.fail_on]:
        sys.stdout.flush()
        print(f"FAIL: found {worst} personal information (--fail-on {args.fail_on}). Remove it, "
              "or mark columns you have reviewed with --allow.", file=sys.stderr)  # fmt: skip
        return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="govkit", description=__doc__)
    p.add_argument("--version", action="version", version=f"govkit {__version__}")
    sub = p.add_subparsers(dest="command", required=True, metavar="command")

    d = sub.add_parser("download", help="fetch the open datasets the full demo uses")
    d.add_argument("--dataset", action="append", help="one dataset key (repeatable)")
    d.add_argument("--out", default="data/raw")
    d.add_argument("--refresh", action="store_true", help="download again even if saved")
    d.add_argument("--file", action="append", help="use a file saved by hand (repeatable)")
    d.set_defaults(func=_cmd_download)

    s = sub.add_parser("synth", help="generate the synthetic student services data")
    s.add_argument("--out", default="data/synthetic")
    s.add_argument("--rows", type=int, default=2500)
    s.add_argument("--seed", type=int, default=2026)
    s.set_defaults(func=_cmd_synth)

    ps = sub.add_parser("pii-scan", help="find personal information in a table")
    _add_source(ps)
    ps.add_argument("--out", default="outputs/pii", help="folder for the reports")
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
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (DataError, ValueError, KeyError, FileNotFoundError, RuntimeError) as exc:
        msg = exc.args[0] if isinstance(exc, KeyError) and exc.args else exc
        print(f"error: {msg}", file=sys.stderr)
        return 2
