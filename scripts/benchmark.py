"""Time each tool on synthetic student records of growing size.

    python scripts/benchmark.py                        # 10,000, 50,000 and 200,000 rows
    python scripts/benchmark.py --rows 1000 5000       # other sizes
    python scripts/benchmark.py --out docs/benchmark.md

The records are generated in memory first, so the times are the tools' own,
not the time to read a file. Each tool is timed on its own, with no earlier
scan to reuse. Each size is one run: expect a few percent of variation
between runs, and more between computers.
"""

from __future__ import annotations

import argparse
import platform
import time
from pathlib import Path

from govkit import deid, dictionary, metadata, pii, project, quality, synth

KEY = b"a key used only for timing; real ones come from govkit keygen"


def _timed(fn):
    # Each tool is timed on its own. In a run the dictionary and the privacy
    # steps reuse the scan, so a whole run takes less than the sum of the columns.
    pii.clear_cache()
    start = time.perf_counter()
    fn()
    return time.perf_counter() - start


def measure(rows: int) -> dict:
    demo = project.bundled("demo")
    md_path = demo / "metadata" / "student_services.yaml"
    md = metadata.load(md_path)
    plan = deid.load_plan(demo / "deid" / "student_services.yaml")
    df, _ = synth.generate(rows)
    return {
        "rows": rows,
        "memory_mb": df.memory_usage(deep=True).sum() / 1e6,
        "scan": _timed(lambda: pii.scan_frame(df, "students")),
        "dictionary": _timed(lambda: dictionary.build(df, md)),
        "quality": _timed(lambda: quality.run_for_metadata(md_path, frame=df)),
        "deidentify": _timed(lambda: deid.apply(df, plan, md, key=KEY)),
    }


def table(results: list[dict]) -> list[str]:
    lines = [
        "| Rows | Size in memory | Scan | Dictionary | Quality rules | De-identify |",
        "|---|---|---|---|---|---|",
    ]
    for r in results:
        lines.append(
            f"| {r['rows']:,} | {r['memory_mb']:,.0f} MB | {r['scan']:.1f} s | "
            f"{r['dictionary']:.1f} s | {r['quality']:.1f} s | {r['deidentify']:.1f} s |"
        )
    return lines


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--rows", type=int, nargs="+", default=[10_000, 50_000, 200_000])
    ap.add_argument("--out", help="also write the table to this Markdown file")
    args = ap.parse_args()
    results = []
    for n in args.rows:
        print(f"timing {n:,} rows...", flush=True)
        results.append(measure(n))
    machine = (
        f"{platform.processor() or platform.machine()}, {platform.system()} {platform.release()}"
    )
    lines = table(results) + ["", f"Measured on {machine}, Python {platform.python_version()}."]
    print("\n".join(lines))
    if args.out:
        Path(args.out).write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
