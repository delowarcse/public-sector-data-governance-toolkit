# public-sector-data-governance-toolkit

[![CI](https://github.com/delowarcse/public-sector-data-governance-toolkit/actions/workflows/ci.yml/badge.svg)](https://github.com/delowarcse/public-sector-data-governance-toolkit/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)
[![Docs](https://img.shields.io/badge/docs-mkdocs-blue.svg)](https://delowarcse.github.io/public-sector-data-governance-toolkit/)

Practical, code-backed data governance for public bodies: metadata standards, data dictionaries, quality rules, privacy-by-design checks, responsible AI guidance, and data literacy materials. The `govkit` command turns governance policy into checks that run on the data, on your own computer, and shows where every dataset stands in one catalogue page.

**Try it online:** the hosted web app is being deployed to Streamlit Community Cloud. Until it is, `govkit demo` runs every check on your computer in about 15 seconds, and `govkit app` opens the same app.

## Why this matters

Public bodies answer for the data they hold, but the rules for it usually live in policy documents that nobody checks against the data. Metadata goes out of date, data dictionaries drift from the tables they describe, quality problems are found by whoever relies on the numbers, and personal information turns up in free-text notes that nobody expected to hold it. Since June 2025, Alberta public bodies work under the Access to Information Act and the Protection of Privacy Act, and a privacy office's assessment is only as good as what it knows about the data. Checks that run on every dataset give stewards and privacy offices evidence instead of assurances, and give a governance committee one page that shows what needs attention.

## What it does

| Tool | What it answers | Command |
|---|---|---|
| Metadata standard | Is each dataset described: owner, steward, custodian, classification, retention, lineage, licence, fields? Does the description match the data? | `govkit validate-metadata` |
| Data dictionary | What does each column mean, what values does it hold, how complete is it? | `govkit dictionary` |
| Quality rules | Is the data complete, valid, unique, consistent and current enough? | `govkit quality` |
| Personal information scanner | Which columns, and which free-text notes, hold personal information? | `govkit pii-scan` |
| Data minimization review | Is every piece of personal information held for a stated purpose? Could people be singled out? | `govkit minimize` |
| De-identification | Drop, pseudonymize, mask, redact and generalize fields, then check k-anonymity | `govkit deidentify` |
| Draft privacy impact assessment | A worksheet pre-filled from the metadata and the checks, for the privacy office | `govkit pia-draft` |
| Data catalogue | One page per dataset, with search and filters, and a DCAT file for open data portals | `govkit run` |

Around the tools: a [governance framework](docs/governance-framework.md) with roles, decision rights and a data governance committee; [responsible AI guidance](docs/responsible-ai.md) with an AI use checklist and an algorithmic impact self-assessment, mapped to the NIST AI Risk Management Framework and the Government of Canada's Directive on Automated Decision-Making; a [one-page data literacy guide](docs/data-literacy-guide.md) and three [notebooks](notebooks/) for staff who are not programmers; and a GitHub Action and pre-commit hooks that run the checks automatically.

![The demo catalogue: four datasets with their quality scores, metadata checks and classification](docs/img/catalogue-index.png)

The web app shows each tool on a page; this is de-identification of the synthetic records, with the k and suppression settings to try:

![The de-identification page of the web app](docs/img/app-deidentify.png)

## Quick start

Python 3.10 or later.

```bash
git clone https://github.com/delowarcse/public-sector-data-governance-toolkit
cd public-sector-data-governance-toolkit
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[app]"
govkit demo
```

`govkit demo` copies a small catalogue into `govkit-demo/`, generates the synthetic records and a key for pseudonyms, runs every check, and prints:

```text
| Dataset | Classification | Rows | Metadata | Quality | Personal information | De-identified release |
|---|---|---|---|---|---|---|
| authority-enrolment-2025-2026 | public | 12 | pass | 100.0 | none found | - |
| child-care-programs-2026-09 | public | 690 | pass | 99.97 | none found | - |
| school-enrolment-2025-2026 | public | 134 | pass | 100.0 | none found | - |
| student-services-synthetic | protected-b | 2,500 | 4 warnings | 99.72 | 14 fields | k = 5 met, 78 suppressed |
```

Open `govkit-demo/outputs/catalogue/index.html` to browse the catalogue, or run `govkit app` for the web app. On Linux and macOS, `make demo` does the same.

On your own data, `govkit init my-catalogue` starts a project with a working example and blank templates; [the tutorial](docs/tutorial-own-data.md) describes a table, adds quality rules and runs every check. Each tool also runs on its own, on any CSV, TSV, Excel, Parquet, DuckDB or SQLite table:

```bash
govkit pii-scan my_table.csv
govkit dictionary my_table.csv --draft-metadata metadata/my_table.yaml
govkit validate-metadata metadata/
govkit quality metadata/my_table.yaml
```

A Docker image runs the same commands: `docker build -t govkit .` then `docker run --rm -p 8501:8501 govkit` for the web app.

## Method

- **Metadata.** One YAML file per dataset, with terms borrowed from W3C DCAT where one exists, records what the dataset is, who answers for it, its classification, retention, lineage, licence and every field. The validator checks the file against the standard (a pydantic model, also exported as a JSON Schema), then opens the data and checks the two against each other: every column described, values of the declared type, personal information marked where the scanner finds it, the data as current as its update frequency promises. Problems come back as 20 coded checks (M001 to M020) with a severity and a plain message. [The standard](docs/metadata-standard.md)
- **Data dictionary.** Profiling gives what can be counted (type, missing values, distinct values, ranges, an example); the metadata gives what only people know. Every value is read as text, so a date stored as a spreadsheet number, or a dash standing in for a missing value, shows up as what it is. Examples of personal information are masked.
- **Quality rules.** Rules in YAML name a dimension (completeness, validity, uniqueness, consistency, timeliness), one of 14 kinds of check, and the share of rows that must pass; more are derived from what the metadata declares, so nothing is written twice. All rules run in one pass of [pandera](https://pandera.readthedocs.io/). A rule's score is the share of the rows it applies to that pass, a dimension's score is the mean of its rules, and the dataset's score is the mean of its dimensions. [Quality rules](docs/quality-rules.md)
- **Personal information scanner.** First each column is classified from its name and values; then every other column is read as free text, cell by cell, with patterns for names (7,092 first names from Alberta's baby names data, followed by a surname), e-mail addresses, phone numbers, Alberta health numbers, social insurance numbers (with the check digit), street addresses, postal codes and dates of birth, plus the context words that make a bare number personal. Reports show masked values only. [Privacy by design](docs/privacy.md)
- **De-identification.** A written plan says what happens to each field: keep, drop, keyed pseudonym (HMAC-SHA256), generalize, mask or redact. govkit then checks k-anonymity on the named quasi-identifiers, coarsening the one with the most distinct values one step at a time (the greedy search of Sweeney's Datafly algorithm) until few enough records sit in small groups to suppress them within a limit. It reports records that share a sensitive value with their whole group, and rescans the output for anything left. If k cannot be met, it writes no data file.
- **Draft PIA and catalogue.** The draft privacy impact assessment gathers what the metadata and the checks know and leaves the program's questions open. The catalogue is a folder of static HTML pages that open from a shared drive, plus `catalogue.jsonld` in DCAT for other catalogues to harvest.
- **Testing the tools.** The synthetic data plants personal information and quality defects at known positions, so the scanner's recall and each rule's catch are measured rather than assumed. 179 tests cover 98% of the package.

## Results

Every number here comes from running the code: `python scripts/results.py --out docs/results.md --perf` computes them and writes [docs/results.md](docs/results.md), which has the full tables. Run `govkit download` first to use the full open datasets; without it, the samples stand in. The demo table above comes from `govkit demo`.

**Scanner recall on synthetic data.** For each of five seeds (2026 to 2030), 2,500 synthetic records with personal information in 12 whole columns and 1,964 to 2,021 items planted in free-text case notes: all 12 columns and every planted item were found, 100% recall, with nothing flagged that was not planted.

| Type | Planted (five seeds) | Found |
|---|---|---|
| Person's name | 4,385 | 4,385 |
| Phone number | 1,889 | 1,889 |
| Health number | 797 | 797 |
| E-mail address | 637 | 637 |
| Postal code | 626 | 626 |
| Street address | 626 | 626 |
| Date of birth | 508 | 508 |
| Social insurance number | 465 | 465 |

These figures flatter the scanner: the synthetic notes and the patterns were written by the same person. Expect lower recall on real notes.

**False positives on open data that holds no personal information:**

| Dataset (full file) | Filled cells | Flagged | Share | After review |
|---|---|---|---|---|
| School enrolment | 46,740 | 19 | 0.04% | 0 |
| School authority enrolment | 5,742 | 0 | 0.00% | 0 |
| Child care programs and inspections | 261,845 | 51,336 | 19.61% | 0 |

The school flags are schools named after people ("Dr. Gladys McKelvie Egbert School", "Father Henri Voisin"). The child care flags are three whole columns, the business addresses, postal codes and phone numbers of licensed programs: the right kind of value, but not about a person. Once a steward marks a reviewed column `personal_information: none` in the metadata, the scanner leaves it out. The rules for organization names were tuned on these files, so the rates are optimistic for other data.

**Metadata.** All four demo files pass. The synthetic dataset has 4 warnings: three from its planted defects (values outside the allowed list, missing postal codes, repeated record ids) and one because its privacy impact assessment is not marked complete.

**Data quality.**

| Dataset | Rows | Rules | Score | Rules short of their threshold |
|---|---|---|---|---|
| School enrolment (full file) | 2,337 | 41 | 100.0 | none |
| School authority enrolment (full file) | 319 | 37 | 100.0 | none |
| Child care (full file) | 17,112 | 33 | 99.98 | 12 missing inspection dates; 26 postal codes that are not Alberta's; 1 implausible remedy date |
| Student services (synthetic) | 2,500 | 32 | 99.72 | 8 rules, all failing on planted defects |

The generator plants seven kinds of defect in known rows: missing and malformed postal codes, repeated record ids, service end dates before start dates, closed cases with no end date, birth dates in the future, and inconsistent capitalization. Each is caught by exactly the rows planted (a birth date in the future also fails the school-age rule, hence eight rules). The demo runs 143 rules on its four datasets, 26 written by hand and 117 derived from the metadata, using all 14 kinds of check.

**Privacy review and de-identification of the synthetic records.** 14 of 25 fields hold personal information, each with a recorded purpose. Date of birth, gender and postal code together single out 100% of the 2,500 records. The demo plan (k = 5, at most 5% suppressed) met k by coarsening postal codes to 2 characters and birth dates to 5-year bands, suppressing 78 records (3.1%) and leaving 72 groups, the smallest with 5 records; precision kept 63%. 19 released rows sit in groups where everyone has the same support category, which k-anonymity alone does not prevent, and the report says so. A rescan of the release found no direct identifiers and nothing left in the redacted notes.

**Speed.** On a desktop with an Intel Core i7-6700 (3.4 GHz), scanning 50,000 synthetic records with free-text notes took 10.9 s, the quality rules 1.1 s and de-identification 7.2 s; the full child care file (17,112 rows) scanned in 2.2 s. Every check on 200,000 synthetic records took 1 min 42 s and at most 648 MB of memory. [Performance](docs/performance.md) has the limits and a benchmark at 10,000 to 200,000 rows.

## Data

| Dataset | Publisher | Licence |
|---|---|---|
| [Student enrolment by school authority and grade level](https://open.alberta.ca/opendata/student-enrolment-by-school-authority-and-grade-level), 2025/2026, by school and by authority | Government of Alberta, Education and Childcare | [Open Government Licence - Alberta](https://open.alberta.ca/licence) |
| [Child Care Information](https://open.alberta.ca/opendata/childcareinformation), September 2026 | Government of Alberta, Education and Childcare | Open Government Licence - Alberta |
| [Frequency and ranking of baby names by year and gender](https://open.alberta.ca/opendata/frequency-and-ranking-of-baby-names-by-year-and-gender), 1980 to 2025 (the scanner's list of first names) | Government of Alberta, Service Alberta | Open Government Licence - Alberta |

All were downloaded on December 22, 2026. Contains information licensed under the Open Government Licence - Alberta.

`govkit download` fetches them and writes a provenance record for each, with the URLs, licence, download time and a SHA-256 checksum; `govkit download --file` takes a file saved by hand if the portal blocks the download. Only small extracts are committed, in [data/sample](data/sample/README.md). The student services records are synthetic, generated from a seed by `govkit synth`: the people are random combinations of common names, phone numbers use the 555-0100 to 555-0199 range set aside for fiction, and e-mail addresses use domains reserved for examples.

Running the checks on the published files found real things worth knowing, described in [Data](docs/data.md): missing dates written as `-` and missing values as the text `null`, dates stored as spreadsheet serial numbers, placeholder postal codes, and a catalogue record that lags its data (on December 22, 2026 the portal gave the child care data's coverage as ending June 30, 2023, while its newest file covers inspections up to September 30, 2026).

## Governance and privacy

- **Offline by default.** Every check runs on your computer, and no tool calls an AI model. The only command that uses the network is `govkit download`, which fetches the demo's open data. The web app listens only on the computer it runs on unless you choose otherwise, with Streamlit's usage statistics turned off.
- **Reports do not repeat what they find.** Personal information in scan reports, dictionaries and catalogue pages is masked, and free text that holds it is never quoted.
- **Keys stay with the custodian.** `govkit keygen` makes a random 256-bit key for pseudonyms and refuses to overwrite one; new projects get a `.gitignore` that keeps keys and outputs out of version control. Pseudonymized data is still personal information.
- **No real personal information.** The repository holds only open data about schools and child care programs, and synthetic records.
- **Alberta context.** The privacy tools are built around the questions a privacy office asks under Alberta's [Protection of Privacy Act](https://www.alberta.ca/about-the-protection-of-privacy-act) and [Access to Information Act](https://www.alberta.ca/access-to-information-act), which replaced the Freedom of Information and Protection of Privacy Act in June 2025; the PIA draft points to the [Office of the Information and Privacy Commissioner's](https://oipc.ab.ca/legislation/popa/) template and guidance. govkit is a set of tools, not legal advice: nothing it produces says that a collection, use or release is lawful, and those decisions belong to the organization and its privacy office.

## Limitations and next steps

- The scanner works on patterns and a name list. It misses names not in Alberta's birth records, surnames on their own, addresses without a street number, identifier formats it does not know, and sensitive facts written in prose, and it does not read images or PDFs. A clean scan does not prove a table holds no personal information.
- k-anonymity counts records, not people, and protects only against matching on the quasi-identifiers named in the plan. It does not cover repeated releases or small populations, and de-identified data is safer, not anonymous.
- The quality score is a mean of pass rates, so a high score can hide a small group of bad rows: the 99.72 of the synthetic data includes 30 records with no postal code. The report lists every failing rule for that reason.
- Everything runs in memory on one computer; the limits are in [Performance](docs/performance.md).
- The demo's governance roles and the synthetic data office are illustrative.
- Next: a bilingual (English and French) metadata profile, checks on lineage between datasets, a scanner pass for sensitive facts in prose, and people counted per group in the k-anonymity check.

## Documentation

The [documentation site](https://delowarcse.github.io/public-sector-data-governance-toolkit/) has [getting started](docs/getting-started.md), [a tutorial on your own data](docs/tutorial-own-data.md), the [configuration reference](docs/configuration.md), [every command](docs/cli.md), the [FAQ](docs/faq.md), and an [adoption plan](docs/adoption.md). Contributions are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md), the [code of conduct](CODE_OF_CONDUCT.md) and the [security policy](SECURITY.md).

## Author

Delowar Hossain, PhD. [linkedin.com/in/delowar-hossain-phd-2bb479b9](https://www.linkedin.com/in/delowar-hossain-phd-2bb479b9)

Licensed under the [MIT licence](LICENSE). To cite this work, see [CITATION.cff](CITATION.cff).
