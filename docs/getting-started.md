# Getting started

## Install

govkit needs Python 3.10 or newer.

```bash
git clone https://github.com/delowarcse/public-sector-data-governance-toolkit
cd public-sector-data-governance-toolkit
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[app]"
```

The `app` extra adds the web app; leave it out if you only want the commands. Add `dev` and `docs` (`pip install -e ".[dev,docs,app]"`) to run the tests and build this site.

Once a release is published to PyPI, `pip install public-sector-data-governance-toolkit` (or `"public-sector-data-governance-toolkit[app]"`) installs the same package without a copy of the code, with the demo bundled.

No Python? The [Docker image](#docker) runs the same commands.

## Run the demo

```bash
govkit demo
```

This takes about 15 seconds. It copies a small demo catalogue into a new folder, `govkit-demo/`, generates the synthetic student records and a secret key for pseudonyms, and runs every check:

```text
| Dataset | Classification | Rows | Metadata | Quality | Personal information | De-identified release |
|---|---|---|---|---|---|---|
| authority-enrolment-2025-2026 | public | 12 | pass | 100.0 | none found | - |
| child-care-programs-2026-09 | public | 690 | pass | 99.97 | none found | - |
| school-enrolment-2025-2026 | public | 134 | pass | 100.0 | none found | - |
| student-services-synthetic | protected-b | 2,500 | 4 warnings | 99.72 | 14 fields | k = 5 met, 78 suppressed |
```

Open `govkit-demo/outputs/catalogue/index.html` in a browser to see the catalogue.

The demo's four datasets:

- three extracts of Alberta open data (school enrolment, school authority enrolment, licensed child care programs and their inspections), which hold no personal information;
- a synthetic "student services" dataset: 2,500 made-up referrals of students to support services, with names, birth dates, addresses, health numbers and case notes, all generated from a seed. It exists so the privacy tools have something to find.

## What the demo wrote

| Folder in `govkit-demo/outputs/` | What is in it |
|---|---|
| `metadata/` | The result of every metadata check, for every dataset |
| `dictionary/` | A data dictionary per dataset, as Markdown, CSV and JSON |
| `quality/` | A quality report per dataset: the score, each rule, the failing rows |
| `pii/` | What the scanner found in each table, with masked examples |
| `privacy/` | The data minimization review of the student records |
| `deidentified/` | The de-identified student records and the record of what was done |
| `pia/` | The draft privacy impact assessment for the student records |
| `catalogue/` | The catalogue: `index.html`, a page per dataset, and `catalogue.jsonld` (DCAT) |
| `summary.md` | The table above, and whether every gate passed |

## Run one tool at a time

Each tool also runs on its own, on any CSV, TSV, Excel, Parquet, DuckDB or SQLite table:

```bash
govkit pii-scan my_table.csv                       # find personal information
govkit dictionary my_table.csv --draft-metadata metadata/my_table.yaml
govkit validate-metadata metadata/                 # check every metadata file
govkit quality metadata/my_table.yaml              # run the dataset's quality rules
```

[The tutorial](tutorial-own-data.md) goes through these in order on your own data.

## The web app

```bash
govkit app
```

Opens a browser with six pages: an overview of the demo catalogue, the scanner, the data dictionary, the quality report, de-identification (with the k and suppression settings to try), and the draft PIA. You can upload a file of open or made-up data to try each tool on it. See [Web app](app.md).

## Docker

```bash
docker build -t govkit .
docker run --rm -p 8501:8501 govkit                 # the web app on http://localhost:8501
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD:/work" -w /work govkit govkit run --config govkit.yaml
```

The last command runs every check on a project in the current folder, as your own user so the reports it writes there belong to you. On Windows, leave out `--user` and write `${PWD}` in PowerShell.

## Next

- [Use it on your own data](tutorial-own-data.md)
- [The metadata standard](metadata-standard.md)
- [Frequently asked questions](faq.md)
