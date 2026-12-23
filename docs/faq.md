# Frequently asked questions

## General

**Who is govkit for?**
Small and mid-sized public bodies, school divisions, municipalities and nonprofits that need practical data governance without buying a catalogue product; data stewards preparing data for open release; privacy offices that want evidence about what a dataset holds; and people running data literacy sessions.

**Does it replace a data catalogue product?**
For a few dozen datasets it can serve as one: the catalogue it builds is searchable and can be published anywhere. It has no user accounts, workflow or access requests, so larger organizations will want a catalogue product, and can still use govkit's checks to feed it (the DCAT file is the standard way to exchange catalogue entries).

**Does it send my data anywhere?**
No. Every check runs on your computer. govkit calls no online service and no AI model. The only command that uses the network is `govkit download`, which fetches the demo's open data when you ask it to.

**Does it use AI?**
No. Every check is a written rule that gives the same answer every time. [Responsible AI](responsible-ai.md) has templates for assessing AI tools you may be considering.

**What file types does it read?**
CSV and TSV files, Excel workbooks (`.xlsx`, `.xlsm`, `.xls`), Parquet files, and tables in DuckDB and SQLite databases. Every value is read as text first, so a stray letter in a number column becomes a counted quality problem rather than an error.

## Metadata

**Do I have to fill in every key?**
The required ones, yes: the validator fails until they are filled in, on purpose, so that nothing is published half described. Blank values are reported one by one with where they are. Optional keys can be deleted.

**Our data has columns we have not described yet.**
Check M003 reports them as errors. Describe each one; if a column should not be there, remove it from the data instead.

**The data lives in a system I cannot export to a file.**
If the system can write to a database that DuckDB or SQLite can read, point `distribution.path` at it and give `distribution.table`. Otherwise run `govkit validate-metadata --metadata-only` to check the metadata alone, and add the data checks when an extract is available.

## Quality

**What is a good quality score?**
There is no universal answer, which is why the score is never the whole report. Set a bar for the purpose (for example, `quality_under: 95` in the run file), and read the rules that fall short. A small number of failing rows in the field a decision depends on can matter more than the score.

**We know about a problem and have accepted it. How do we stop it failing every run?**
Lower the rule's `threshold` to the share of rows you accept, or set `severity: warning`. Both are recorded in the rules file, where the next person can see the decision, and the report still lists the rows.

**A rule says "could not run".**
A column it names is not in the data, usually a spelling difference. The report gives the column it looked for.

## Privacy

**The scanner flags a column that is not personal information.**
Review it, then mark the field `personal_information: none` in the metadata with a note saying why (for example, "Reviewed: business addresses of licensed programs"), or pass `--allow COLUMN` to `govkit pii-scan`. The scanner then leaves it out.

**The scan found nothing. Is the table free of personal information?**
Not necessarily. The scanner finds the patterns it knows, and [Privacy by design](privacy.md#what-it-can-miss) lists what it can miss. Read a sample of any free text before release.

**Is de-identified data anonymous?**
No. It is safer, and k-anonymity limits one kind of re-identification, but de-identified data can sometimes be linked back to people, especially pseudonymized data whose key exists. Treat it as needing your privacy office's approval to share.

**k-anonymity cannot be met. What do I change?**
Coarsen the quasi-identifiers further in the plan (birth year to 5-year bands, postal code to fewer characters), drop a quasi-identifier the purpose does not need, raise `max_suppression` if leaving out more records is acceptable, or ask whether the release needs record-level data at all: a summary table may serve the purpose.

**I lost the pseudonym key.**
Pseudonyms already released cannot be recomputed. Create a new key with `govkit keygen` at a new path; the next release will have new pseudonyms that do not link to the old ones.

**Does the draft PIA meet POPA's requirements?**
govkit makes no claim that it does. The draft gathers what the metadata and the checks know and lists questions for the program. Your privacy office decides whether a PIA is needed and what it must contain; the [Office of the Information and Privacy Commissioner](https://oipc.ab.ca/legislation/popa/) publishes guidance for Alberta public bodies.

## Running it

**How do I run it every night?**
Schedule `govkit run --config govkit.yaml` with your scheduler (cron, Windows Task Scheduler, or a CI pipeline). It exits with status 1 when a gate fails. See [Automation](automation.md).

**How large a table can it handle?**
Every check on a table of 200,000 records with free-text notes took under two minutes on a desktop computer, and tables without free text are much faster. govkit holds each table in memory, so the limit is mostly memory. See [Performance](performance.md) for the measurements and what to do with larger tables.

**Where do I report a bug or ask a question?**
Open an issue on [GitHub](https://github.com/delowarcse/public-sector-data-governance-toolkit/issues), with made-up data only. Security problems go through [private reporting](https://github.com/delowarcse/public-sector-data-governance-toolkit/security/advisories/new).
