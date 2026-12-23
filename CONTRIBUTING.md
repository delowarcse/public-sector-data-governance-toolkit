# Contributing

Thank you for considering a contribution. Bug reports, questions, documentation fixes, new quality rule kinds, new detectors for the scanner, templates and code are all welcome. You do not need to write code to help: a clearer sentence in the data literacy guide or a FAQ answer from your own work is just as useful.

## Set up

```bash
git clone https://github.com/delowarcse/public-sector-data-governance-toolkit
cd public-sector-data-governance-toolkit
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev,docs,app]"
```

## Check your change

```bash
make lint      # ruff check and format check
make test      # pytest with coverage
make demo      # every check on the bundled demo catalogue, about 15 seconds
make docs      # build the documentation site
```

On Windows without `make`, run the commands from the Makefile directly, for example `python -m pytest --cov=govkit` or `govkit demo`.

While iterating, run one file: `python -m pytest tests/test_pii.py`.

Some pages are written by scripts, and a test compares them with what the script would write:

```bash
python scripts/cli_reference.py              # docs/cli.md, after changing a command or its help
python scripts/build_notebooks.py --execute  # the notebooks, after changing what they show
python scripts/results.py --out docs/results.md --perf   # the results page
```

## Submit

1. Open an issue first for anything larger than a small fix, so we can agree on the approach.
2. Create a branch, make focused commits with clear messages, and add or update tests.
3. Keep the rules of the project:
   - public open data or synthetic data only; never commit personal or confidential information, not even in a test or an issue;
   - every number in the README or docs must come from running the code;
   - everything runs offline; anything that calls an external service is opt-in and documented;
   - a scanner change must keep finding every planted item in the synthetic data (`tests/test_pii.py` checks this), and should say what it does to the false-positive rate on the open data;
   - error messages say what is wrong and how to fix it, in plain words;
   - plain ASCII in documentation.
4. Open a pull request and fill in the template. CI must pass.

## Good first issues

Issues labelled `good first issue` are small and self-contained, with pointers to the files involved. Comment on one to claim it.

## Releasing (maintainers)

1. Update `CHANGELOG.md` and the version in `pyproject.toml`, `src/govkit/__init__.py` and `CITATION.cff`.
2. Tag `vX.Y.Z` and publish a GitHub release. The release workflow builds the package and publishes it to PyPI through trusted publishing, and Zenodo archives the release with a DOI.
