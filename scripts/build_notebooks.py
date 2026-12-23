"""Build the three data literacy notebooks in notebooks/, and run them.

    python scripts/build_notebooks.py --execute

The notebooks are written for staff who are not programmers: each short
code cell is there to show a result, and the text around it says what to
look at. They use the demo's open data samples and synthetic records, so
they run anywhere govkit is installed.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import nbformat
from nbclient import NotebookClient
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "notebooks"

SETUP = """import pandas as pd
from govkit import dictionary, metadata, project, quality
from govkit.io import read_table

pd.set_option("display.max_colwidth", 80)
DEMO = project.bundled("demo")      # the demo's metadata, rules and plans
SAMPLE = project.bundled("sample")  # small extracts of three open datasets"""


def md(text: str):
    return new_markdown_cell(text.strip())


def code(text: str):
    return new_code_cell(text.strip())


def reading_a_data_dictionary():
    return [
        md("""
# Reading a data dictionary

A data dictionary tells you what each column in a table means, what values
it can hold, and how complete it is. Reading one before you use a dataset
saves you from the most common mistakes: adding up the wrong column,
treating a placeholder as a value, or not noticing that a field is mostly
empty.

This notebook builds the dictionary for a real open dataset, **student
enrolment by school** published by the Government of Alberta, and shows how
to read it. You do not need to change any code: run each cell (Shift+Enter)
and read the result.
"""),
        code(SETUP),
        md("""
## The data

Each row is one school. These are the first few rows of the sample.
"""),
        code("""
table = read_table(SAMPLE / "school_enrolment.csv").frame
table.head(3)
"""),
        md("""
## The dictionary

The metadata file for this dataset describes every column. govkit merges
those descriptions with what it finds in the data itself.
"""),
        code("""
md_file = metadata.load(DEMO / "metadata" / "school_enrolment.yaml")
d = dictionary.build(table, md_file)
pd.DataFrame([
    {"field": e.field, "type": e.type, "description": e.description, "values": e.values,
     "missing": f"{e.missing_share:.0%}"}
    for e in d.entries
]).head(12)
"""),
        md("""
## How to read each column

- **type** says what kind of value the field holds. `integer` fields can be
  added up; `category` fields are labels (you count them, you do not add
  them); an `identifier` names one thing and should never be averaged.
- **values** sums up what is actually there: the allowed values for a
  category, the range for numbers and dates.
- **missing** is the share of rows with no value. A field that is 40%
  missing cannot tell you much about the whole population.

**Try it:** which field would you use to count Grade 3 students? Which
field tells you whether a school is public, separate, francophone, charter
or private?
"""),
        md("""
## When a placeholder looks like a value

Some datasets write a dash or the word `null` instead of leaving a cell
empty. The child care file does both. Its metadata lists those markers, so
the dictionary counts them as missing:
"""),
        code("""
care = read_table(SAMPLE / "child_care.csv").frame
care_md = metadata.load(DEMO / "metadata" / "child_care.yaml")
spec = care_md.field("Remedy_Date")
print("Markers that mean 'no value':", spec.missing_values)
print("Rows holding a dash:", int((care["Remedy_Date"] == "-").sum()), "of", len(care))
entry = next(e for e in dictionary.build(care, care_md).entries if e.field == "Remedy_Date")
print("Missing, by the dictionary:", f"{entry.missing_share:.0%}")
"""),
        md("""
Without that line in the metadata, a count of "rows with a remedy date"
would include every dash.

## A dataset with no metadata yet

govkit can still draft a dictionary from the data alone. Types are guessed
and descriptions are blank: a starting point for the people who know the
data to fill in, not a finished document.
"""),
        code("""
draft = dictionary.build(care)
pd.DataFrame([{"field": e.field, "guessed type": e.type, "values": e.values}
              for e in draft.entries]).head(8)
"""),
        md("""
Look at `Phone_Number`: it holds only digits, so it was guessed to be an
integer, with a "range" from about 3 billion to 8 billion. Nobody adds up
phone numbers. A draft needs a person who knows the data to correct guesses
like this one before anyone relies on it.

## What to take away

1. Read the description and the type before you use a field.
2. Check the missing share: a mostly empty field cannot speak for everyone.
3. Ask whether the dataset uses placeholders such as `-` or `null`.
4. If there is no dictionary, ask for one, or draft it with
   `govkit dictionary your_file.csv --draft-metadata metadata.yaml`.
"""),
    ]


def is_this_data_good_enough():
    return [
        md("""
# Is this data good enough?

No dataset is perfect. The useful question is whether it is good enough
for what you want to do with it. Data quality has a few everyday
dimensions:

| Dimension | The question it asks |
|---|---|
| Completeness | Is everything filled in that should be? |
| Validity | Do values have the right form (a real date, a postal code that looks like one)? |
| Uniqueness | Is each thing recorded once? |
| Consistency | Do related values agree (an end date after its start date)? |
| Timeliness | Is the data recent enough? |

govkit checks each dimension with written rules and gives a score out of
100. This notebook runs those rules on two datasets and shows why the
score is only the start of the conversation. Rules that depend on the date
(such as "the newest inspection is recent") are judged against the date the
data was last updated, not today, so the results here do not change when
you rerun the notebook.
"""),
        code(SETUP),
        md("""
## An open dataset: licensed child care programs

The rules come from two places: the metadata (required fields, types,
allowed values) and a rules file written for this dataset.
"""),
        code("""
care = quality.run_for_metadata(
    DEMO / "metadata" / "child_care.yaml",
    data_paths={"child-care-programs-2026-09": SAMPLE / "child_care.csv"},
)
print(f"Score: {care.score} out of 100, from {len(care.rules)} rules on {care.rows} rows")
pd.Series(care.dimensions, name="score")
"""),
        md("""
A high score. But one rule allows a small shortfall on purpose: a program
may lack its licensed capacity in up to 1% of rows. Here is what that rule
found:
"""),
        code("""
capacity = next(r for r in care.rules if r.id == "capacity-filled")
print(capacity.description, "-", capacity.failed, "of", capacity.applies, "rows missing")
"""),
        md("""
Whether that matters depends on the question. For a count of programs it
does not. For the total number of licensed spaces in a town, every missing
capacity is a hole in the answer.

## Synthetic student records with known problems

This dataset is made up, and problems were planted in it on purpose, so we
know the right answers.
"""),
        code("""
from govkit import synth

records, _ = synth.generate()
services = quality.run_for_metadata(DEMO / "metadata" / "student_services.yaml",
                                    frame=records)
print(f"Score: {services.score} out of 100, {len(services.failed)} rules fall short")
pd.DataFrame([{"rule": r.id, "what it checks": r.description, "rows failing": r.failed}
              for r in services.failed])
"""),
        md("""
The score is 99.7, yet behind it are 30 students with no postal code, 7
closed referrals with no end date and 5 birth dates in the future. If the
data will plan bus routes, the 30 missing postal codes are 30 students who
may not get a bus. A single score hides that; the list of rules does not.

## Questions to ask before you use a dataset

1. What decision will this data inform, and which fields does that rely on?
2. Do the rules on those fields pass? If not, how many rows fail, and which?
3. Are the failures random, or concentrated in one place or group?
4. Is the data recent enough for the decision?
5. Who can fix the problems at the source, so they do not come back?
"""),
    ]


def sharing_data_safely():
    return [
        md("""
# Sharing data safely

Before a dataset leaves the program that collected it, three questions
matter: what personal information is in it, could anyone be identified
from what is left once names are removed, and is the sharing authorized.
This notebook works through the first two on synthetic student records.
The people in it are made up.
"""),
        code(
            SETUP
            + """
from govkit import deid, minimize, pii, synth

records, _ = synth.generate()
services_md = metadata.load(DEMO / "metadata" / "student_services.yaml")"""
        ),
        md("""
## 1. What personal information is in the table?

The scanner looks at column names and values, and inside free text such as
case notes. It runs on this computer and sends nothing anywhere.
"""),
        code("""
scan = pii.scan_frame(records, "student records")
pd.DataFrame([{"column": c.column, "kind": c.pii_type, "category": c.category,
               "masked example": c.examples[0] if c.examples else ""}
              for c in scan.columns if c.pii_type])
"""),
        md("""
**Direct** identifiers name a person on their own. **Quasi**-identifiers do
not, but can when combined. The case notes hide more:
"""),
        code("""
found = scan.summary()["items_in_text_by_type"]
pd.Series(found, name="items found in case_notes").sort_values(ascending=False)
"""),
        md("""
## 2. Is removing names enough?

No. Date of birth, gender and postal code are ordinary details, yet
together they can single a person out.
"""),
        code("""
review = minimize.review(records, services_md)
print(f"{', '.join(review.quasi_identifiers)} single out "
      f"{review.unique_on_quasi:.0%} of the {review.rows:,} records")
"""),
        md("""
Every record is unique on those three fields. Anyone who knows a student's
birth date, gender and postal code could find their record, and read their
support needs.

## 3. De-identify, and check

The demo's plan drops direct identifiers, replaces the student number with
a pseudonym, redacts the notes and coarsens the quasi-identifiers. govkit
then checks **k-anonymity**: every combination of quasi-identifier values
must be shared by at least k records (here 5). Where groups are still too
small it coarsens further, and suppresses what is left.
"""),
        code("""
plan = deid.load_plan(DEMO / "deid" / "student_services.yaml")
key = b"a key made for this notebook only; a real one comes from govkit keygen"
release, result = deid.apply(records, plan, services_md, key=key)
k = result.kanon
print(f"k = {k.k} met: {k.achieved}")
print("Generalized to:", ", ".join(f"{q} {lv}" for q, lv in k.levels.items()))
print(f"Suppressed {k.suppressed_rows} records ({k.suppressed_share:.1%})")
release[["student_id", "birth_year", "gender", "postal_area", "service_type", "case_notes"]].head()
"""),
        md("""
## 4. What k-anonymity does not cover

Groups of 5 stop someone from matching a single record. But if all 5
records in a group share the same support category, anyone who can place
a person in that group learns it anyway:
"""),
        code("""
for d in result.diversity:
    print(f"{d.rows_in_uniform_classes} released rows are in groups where everyone has the "
          f"same {d.field}")
"""),
        md("""
Those groups need more coarsening, or should be left out. And no check
replaces the question of authority: a privacy office decides whether the
sharing is allowed at all. `govkit pia-draft` gathers these findings into a
draft for them.

## Before you share, check

1. Every field has a purpose, and the release holds only what its purpose needs.
2. Direct identifiers are dropped or pseudonymized, and free text is redacted.
3. Quasi-identifiers are coarse enough that groups have at least k records.
4. No group shares one sensitive value.
5. The privacy office has approved the release, and an agreement covers it.
"""),
    ]


NOTEBOOKS = {
    "01-reading-a-data-dictionary.ipynb": reading_a_data_dictionary,
    "02-is-this-data-good-enough.ipynb": is_this_data_good_enough,
    "03-sharing-data-safely.ipynb": sharing_data_safely,
}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--execute", action="store_true", help="run each notebook and keep outputs")
    args = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    for name, build in NOTEBOOKS.items():
        nb = new_notebook(cells=build())
        # nbformat gives each cell a random id; ids from the position keep rebuilds identical.
        for i, cell in enumerate(nb.cells):
            cell["id"] = f"cell-{i:02d}"
        nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3",
                                     "language": "python"}  # fmt: skip
        if args.execute:
            # No timing metadata, so rebuilding unchanged notebooks changes no bytes.
            NotebookClient(nb, timeout=600, kernel_name="python3", record_timing=False,
                           resources={"metadata": {"path": str(OUT)}}).execute()  # fmt: skip
        with open(OUT / name, "w", encoding="utf-8", newline="\n") as f:
            nbformat.write(nb, f)
        print(f"wrote {OUT / name}")


if __name__ == "__main__":
    main()
