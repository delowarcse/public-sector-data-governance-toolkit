# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [semantic versioning](https://semver.org/).

## [0.1.0] - Unreleased

### Added

- A metadata standard in YAML, with terms from W3C DCAT, for what a dataset is, who answers for it (owner, steward, custodian), its classification, retention, lineage, licence and fields. `govkit validate-metadata` checks each file against the standard and against the data it describes, with 20 coded checks and plain messages, and `govkit schema` writes the standard as a JSON Schema for editors.
- Data dictionaries built from the data (type, missing values, distinct values, ranges, masked examples) with the metadata's descriptions merged in, and a draft metadata file for a table that has none.
- Declarative data quality rules in YAML, run with pandera: 14 kinds of check across completeness, validity, uniqueness, consistency and timeliness, rules derived from the metadata so nothing is written twice, a pass threshold per rule, and scores by rule, dimension and dataset, in HTML, JSON and Markdown.
- A personal information scanner for whole columns and for free text: names, addresses, postal codes, phone numbers, e-mail addresses, dates of birth, health numbers and social insurance numbers (with the check digit), plus columns flagged from their headers. Reports show masked values only, and a scan can be scored against a synthetic truth file.
- A data minimization review: each piece of personal information next to its stated purpose, and how many records the quasi-identifiers single out.
- De-identification from a written plan: drop, keyed pseudonyms (HMAC-SHA256, with `govkit keygen`), generalization of dates, postal codes and numbers, masking and redaction of free text, then a k-anonymity check that generalizes further and suppresses records within a limit, and reports groups where everyone shares a sensitive value.
- A draft privacy impact assessment worksheet pre-filled from the metadata and the checks, with the questions only the program can answer.
- `govkit run`, which runs every check on every dataset a run file lists, with gates for CI, and builds a static HTML catalogue with search and a DCAT JSON-LD export.
- `govkit init` for a new project, `govkit demo` for the bundled demo catalogue, and `govkit app`, a Streamlit web app that listens only on the computer by default.
- Downloads of three Government of Alberta open datasets with provenance, and a synthetic student services dataset with personal information and quality defects planted in known places.
- Readers for CSV, TSV, Excel (`.xlsx`, `.xlsm`, `.xls`), Parquet, DuckDB and SQLite.
- A GitHub Action that runs every check in CI, and pre-commit hooks for the metadata check and the scanner.
- Templates for metadata, quality rules, de-identification plans, a PIA worksheet, an AI use checklist and an algorithmic impact self-assessment.
- A governance framework, responsible AI guidance, a one-page data literacy guide, three data literacy notebooks, a documentation site, a Dockerfile and CI.
