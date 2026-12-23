# Use it on your own data

This tutorial sets up a catalogue for your own datasets in about half an hour: describe a table, check it, add quality rules, and, if it holds personal information, review and de-identify it. Every command works on CSV, TSV, Excel, Parquet, DuckDB and SQLite tables.

If you want to follow along without your own data, step 2 shows how to make a table of made-up student records.

## 1. Start a project

```bash
govkit init my-catalogue
cd my-catalogue
govkit run
```

`govkit init` writes a small working project: one made-up dataset (40 library programs), its metadata and quality rules, a run file, and blank templates for everything govkit reads. `govkit run` checks it:

```text
| Dataset | Classification | Rows | Metadata | Quality | Personal information | De-identified release |
|---|---|---|---|---|---|---|
| library-programs-2026 | public | 40 | 1 warning | 99.62 | none found | - |
```

The quality report finds the two problems planted in the example: a program with no branch, and one whose end date is before its start date. Open `outputs/catalogue/index.html` to see the catalogue page.

The layout:

```text
my-catalogue/
  govkit.yaml          the run file: which metadata, which steps, when to fail
  data/                the data files
  metadata/            one metadata file per dataset
  rules/               quality rules, one file per dataset
  templates/           blank templates with every option explained
```

## 2. Add a table

Put your file in `data/`. To practise on made-up data instead:

```bash
govkit synth --out data --rows 500
```

This writes `data/student_services.csv`: 500 synthetic referrals of students to support services, with names, birth dates, addresses, guardians' phone numbers, health numbers and free-text case notes. Every person in it is invented by a seeded script.

## 3. Look for personal information first

Before you describe or share a table, find out what is in it:

```bash
govkit pii-scan data/student_services.csv
```

```text
Scanned student_services.csv: 500 rows, 25 columns, 11,948 filled cells, on this computer: nothing was sent anywhere.
Columns with personal information: 12
  student_id                   IDENTIFIER      direct    column name
  first_name                   PERSON_NAME     direct    column name and values
  ...
  health_number                HEALTH_NUMBER   direct    column name and values
Personal information inside other columns: 381 items
  case_notes                   PERSON_NAME     166 in 166 rows
  case_notes                   PHONE           64 in 64 rows
  ...
```

The scanner reads column names, column values and free text. It runs on your computer and sends nothing anywhere. See [Privacy by design](privacy.md) for what it looks for and what it can miss.

## 4. Draft the metadata and the data dictionary

```bash
govkit dictionary data/student_services.csv --draft-metadata metadata/student_services.yaml
```

This profiles every column and writes two things:

- a draft data dictionary in `outputs/dictionary/` (types, value ranges, missing values, masked examples);
- `metadata/student_services.yaml`, a metadata file with everything the data can tell you filled in: the field names, guessed types, and the personal information the scanner found. Free text with personal information in it gets a note saying what was found.

Everything only a person can know is left blank on purpose. Check the file:

```bash
govkit validate-metadata metadata/student_services.yaml
```

```text
FAIL  metadata\student_services.yaml: 42 errors, 0 warnings
      M001 error title: is empty: fill it in
      M001 error description: is empty: fill it in
      M001 error keywords: needs at least one entry
      ...
      M001 error fields[24].description (case_notes): is empty: fill it in
```

Work through the list. For each dataset you will need to decide:

- **who is responsible**: the owner (accountable for the data and decisions about it), the steward (its meaning, quality and documentation) and the custodian (the systems that hold it). Write roles, not names: roles survive staff changes. See [the governance framework](governance-framework.md);
- **its classification and access**: for example `protected-b` and `restricted`;
- **why each piece of personal information is kept** (`purpose` on each field), and for the dataset as a whole, the purpose, the legal authority as your privacy office states it, and the status of the privacy impact assessment;
- **retention**: the records schedule, how long the data is kept, and what happens to it after;
- **lineage**: where the data comes from and what was done to it on the way;
- **a description of every field**, in plain language, for someone who has never seen the data.

The guessed types need checking too. A column of phone numbers holds only digits, so it may be guessed as `integer`; change it to `string`. Mark codes and numbers that identify something (`student_id`) as `identifier`, so nobody adds them up.

Run `govkit validate-metadata` again after each round of edits. When the file follows the standard, the validator moves on to comparing it with the data: is every column described, do values match their types and allowed values, is the personal information marked. [The metadata standard](metadata-standard.md) lists all twenty checks.

## 5. Add quality rules

The metadata already gives some rules for free: required fields are filled in, values match their type and allowed values, fields marked unique have no repeats. Add rules for what only you know about the data in `rules/student_services.yaml`:

```yaml
from_metadata: true
rules:
  - id: end-after-start
    dimension: consistency
    check: compare
    description: Services end on or after they start.
    left: service_end
    op: ">="
    right: service_start
  - id: closed-has-end-date
    dimension: consistency
    check: required_if
    description: Every closed referral has an end date.
    column: service_end
    when: {column: status, equals: closed}
```

Name the file in the metadata (`quality_rules: ../rules/student_services.yaml`), then:

```bash
govkit quality metadata/student_services.yaml
```

`templates/quality-rules.yaml` has an example of each of the fourteen kinds of check. [Quality rules](quality-rules.md) explains how rules are scored.

## 6. If the data holds personal information

Review whether all of it is needed:

```bash
govkit minimize metadata/student_services.yaml
```

The review lists each piece of personal information with its recorded purpose, flags fields kept for the same purpose (are all of them needed?), and measures how many records could be singled out by their quasi-identifiers, such as birth date, gender and postal code together.

To share a de-identified copy, write a plan. Copy `templates/deidentification-plan.yaml` to `deid/student_services.yaml` and say what happens to every field:

```yaml
purpose: Planning support services across schools, without names
key_file: ../keys/pseudonym.key
quasi_identifiers: [date_of_birth, gender, postal_code]
sensitive: [support_category]
k: 5
max_suppression: 0.05
fields:
  record_id: drop
  student_id: pseudonymize
  first_name: drop
  date_of_birth: {generalize: year, rename: birth_year}
  postal_code: {generalize: fsa, rename: postal_area}
  case_notes: redact
  # ... one line for every other field
```

Create the key for pseudonyms once, and keep it with the data custodian, out of version control:

```bash
govkit keygen keys/pseudonym.key
```

Name the plan in the metadata (`deidentification: ../deid/student_services.yaml`) and run it:

```bash
govkit deidentify metadata/student_services.yaml
```

```text
De-identified student-services-synthetic: 500 rows in, 483 rows out
  k-anonymity with k = 5: met; 17 records suppressed; smallest group 5
  direct identifiers left: none
```

If k cannot be met within `max_suppression`, govkit writes no data file and exits with status 1, so a release that misses its bar never appears by accident.

Finally, draft the privacy impact assessment worksheet for your privacy office:

```bash
govkit pia-draft metadata/student_services.yaml
```

The draft is pre-filled from the metadata and the checks, with the questions only the program can answer left open. It is a starting point for your privacy office, not an assessment and not legal advice.

## 7. Run everything

```bash
govkit run
```

`govkit run` finds every metadata file in `metadata/`, runs every step on each dataset, and builds the catalogue. It exits with status 1 when a gate in `govkit.yaml` fails, such as a metadata error or a quality score under a bar you set, so the same command works in a scheduled job or a CI pipeline. See [Automation](automation.md).

## What to keep out of version control

Data files that hold personal information, `outputs/` (reports quote values, masked or not), and every `*.key` file belong only on the systems approved for them. The `.gitignore` that `govkit init` writes already leaves out `outputs/` and keys; add each data file that holds personal information to it.
