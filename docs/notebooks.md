# Data literacy notebooks

Three short notebooks for staff who are not programmers. Each takes about fifteen minutes. The code cells are short, and are there to show a result: the text around them says what to look at and why it matters. They work on the demo's open data extracts and synthetic records, so nothing in them is real personal information.

| Notebook | What it teaches |
|---|---|
| [Reading a data dictionary](https://github.com/delowarcse/public-sector-data-governance-toolkit/blob/main/notebooks/01-reading-a-data-dictionary.ipynb) | What a data dictionary tells you, field by field, on Alberta's school enrolment data. Why a dash or the word "null" in a cell matters. Why a dictionary drafted from data alone needs a person to check it, shown by phone numbers guessed to be integers |
| [Is this data good enough?](https://github.com/delowarcse/public-sector-data-governance-toolkit/blob/main/notebooks/02-is-this-data-good-enough.ipynb) | The five dimensions of data quality, run on the child care inspections data and on synthetic student records. Why a score of 99.7 can hide 30 students with no postal code, and the questions to ask before using a dataset |
| [Sharing data safely](https://github.com/delowarcse/public-sector-data-governance-toolkit/blob/main/notebooks/03-sharing-data-safely.ipynb) | Finding personal information in columns and in free text, why removing names is not enough, what k-anonymity does, and what it does not cover |

GitHub shows each notebook with its results, so they can be read without installing anything.

## Running them

To run the notebooks yourself and change them:

```bash
git clone https://github.com/delowarcse/public-sector-data-governance-toolkit
cd public-sector-data-governance-toolkit
pip install -e . jupyterlab
jupyter lab notebooks
```

Then open a notebook and run each cell in turn with Shift+Enter.

## For people running a session

- Run the three in order: each builds on the one before.
- The questions marked **Try it** work well as small-group discussions.
- To use your own organization's data, replace the file and metadata paths in the first cells. Use only data approved for training, and never real personal information.

`scripts/build_notebooks.py` writes the notebooks and runs them, so their results always come from the current code: `python scripts/build_notebooks.py --execute`.
