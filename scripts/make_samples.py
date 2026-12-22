"""Cut the small extracts in data/sample from the full open data.

    govkit download
    python scripts/make_samples.py

The enrolment sample keeps every school of twelve school authorities, chosen
at random within each kind of authority, and those authorities' rows of the
authority file, so the check that school totals add up to authority totals
still works on the sample. The child care sample keeps every inspection row
of 120 programs chosen at random. Each sample gets a copy of its dataset's
provenance record, with how the sample was drawn.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from govkit.io import read_table, write_table

SEED = 2026
AUTHORITIES_PER_KIND = {"Public": 4, "Separate": 3, "Francophone": 1, "Charter": 2, "Private": 2}
PROGRAMS = 120


def _provenance(raw: Path, out: Path, key: str, rows: int, method: str) -> None:
    prov = json.loads((raw / f"{key}.provenance.json").read_text(encoding="utf-8"))
    prov["sample"] = {"rows": rows, "of_rows": prov["rows"], "method": method, "seed": SEED}
    prov["tidy_file"] = f"{key}.csv"
    (out / f"{key}.provenance.json").write_text(
        json.dumps(prov, indent=2) + "\n", encoding="utf-8", newline="\n"
    )


def make(raw: Path, out: Path) -> list[Path]:
    rng = np.random.default_rng(SEED)
    out.mkdir(parents=True, exist_ok=True)
    schools = read_table(raw / "school_enrolment.csv").frame
    authorities = read_table(raw / "authority_enrolment.csv").frame
    chosen: list[str] = []
    for kind, n in AUTHORITIES_PER_KIND.items():
        codes = sorted(schools.loc[schools["SchoolAuthorityCategory"] == kind,
                                   "SchoolAuthorityCode"].unique())  # fmt: skip
        chosen += list(rng.choice(codes, size=min(n, len(codes)), replace=False))
    s = schools[schools["SchoolAuthorityCode"].isin(chosen)]
    a = authorities[authorities["School Authority Code"].isin(chosen)]
    paths = [write_table(s, out / "school_enrolment.csv"),
             write_table(a, out / "authority_enrolment.csv")]  # fmt: skip
    how = f"every school of {len(chosen)} school authorities chosen at random within each kind"
    _provenance(raw, out, "school_enrolment", len(s), how)
    _provenance(raw, out, "authority_enrolment", len(a), f"the same {len(chosen)} authorities")

    care = read_table(raw / "child_care.csv").frame
    programs = sorted(care["Program_ID_hash"].dropna().unique())
    picked = set(rng.choice(programs, size=PROGRAMS, replace=False))
    c = care[care["Program_ID_hash"].isin(picked)]
    paths.append(write_table(c, out / "child_care.csv"))
    _provenance(raw, out, "child_care", len(c),
                f"every inspection row of {PROGRAMS} programs chosen at random")  # fmt: skip
    return paths


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--raw", default="data/raw")
    p.add_argument("--out", default="data/sample")
    args = p.parse_args(argv)
    for path in make(Path(args.raw), Path(args.out)):
        print(f"wrote {path} ({len(pd.read_csv(path, dtype=str))} rows)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
