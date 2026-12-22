"""Build the first-name list the PII scanner uses, from Alberta's baby names data.

    govkit download --dataset baby_names
    python scripts/build_name_list.py

The list keeps every first name given to at least MIN_BABIES babies born in
Alberta from 1980 to 2025, lowercased. A handful of names that are far more
often ordinary words or place names in Alberta text are left out, so that
"Saint Albert", "Lake Louise" or "Alberta Health" is not read as a person's
name.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

MIN_BABIES = 20
NOT_NAMES = {
    "alberta", "chance", "east", "king", "lake", "major", "north", "prairie", "river", "royal",
    "saint", "silver", "sky", "south", "star", "the", "west", "will",
}  # fmt: skip
OUT = Path(__file__).resolve().parents[1] / "src" / "govkit" / "data" / "given_names.txt"


def build(raw_csv: Path, provenance: Path, out: Path = OUT) -> int:
    df = pd.read_csv(raw_csv, dtype=str, keep_default_na=False)
    babies = df["Frequency"].astype(int)
    names = df["First Name"].str.strip().str.lower()
    totals = babies.groupby(names).sum()
    keep = sorted(n for n, t in totals.items() if t >= MIN_BABIES and n and n not in NOT_NAMES)
    prov = json.loads(provenance.read_text(encoding="utf-8"))
    header = [
        "# First names given to at least 20 babies born in Alberta, 1980 to 2025.",
        f"# Source: {prov['title']}, {prov['publisher']}.",
        f"# {prov['page_url']} (downloaded {prov['downloaded_utc'][:10]}).",
        f"# {prov['attribution']} {prov['licence_url']}",
        f"# Built by scripts/build_name_list.py: {len(keep)} names, lowercased.",
    ]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(header + keep) + "\n", encoding="utf-8", newline="\n")
    return len(keep)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--data", default="data/raw", help="where govkit download saved the data")
    args = p.parse_args(argv)
    data = Path(args.data)
    n = build(data / "baby_names.csv", data / "baby_names.provenance.json")
    print(f"wrote {OUT} with {n} names")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
