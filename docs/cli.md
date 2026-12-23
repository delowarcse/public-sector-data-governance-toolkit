# Commands

Every command prints what it found and where it wrote its reports. Each one
exits with status 0 when it worked and 2 when it could not run (the message
says what to fix). These exit with status 1 when they ran and found a
problem, so a script or a CI job can stop on it:

| Command | Exits with status 1 when |
|---|---|
| `govkit pii-scan` | `--fail-on` is given and that kind of personal information is found |
| `govkit validate-metadata` | a file has errors, or warnings too with `--strict` |
| `govkit quality` | `--fail-under` is given and the overall score is lower |
| `govkit deidentify` | the plan's k cannot be met within its suppression limit |
| `govkit run`, `govkit demo` | a gate in the run file fails |

When `govkit deidentify` misses its k, it writes no data file.

Paths can point at CSV, TSV, Excel, Parquet, DuckDB and SQLite files. For
an Excel file, `--sheet` picks the sheet; for a DuckDB or SQLite file,
`--table` picks the table.

This page is generated from the command line parser by
`scripts/cli_reference.py`.

## govkit init

Start a project: a working example and blank templates.

```text
govkit init [-h] [folder]
```

| Argument | Meaning |
|---|---|
| `folder` | a new or empty folder (default: my-catalogue) |

## govkit run

Every check on every dataset in a config, then the catalogue.

```text
govkit run [-h] [--config CONFIG] [--out OUT] [--today TODAY]
```

| Argument | Meaning |
|---|---|
| `--config` CONFIG | the run file (default: govkit.yaml) |
| `--out` OUT | folder for everything (default: the config's out) |
| `--today` TODAY | check dates as of this day (default: the config's today) |

## govkit demo

Lay out the demo catalogue and run everything on it.

```text
govkit demo [-h] [--out OUT]
```

| Argument | Meaning |
|---|---|
| `--out` OUT | folder for the demo (default: govkit-demo) |

## govkit pii-scan

Find personal information in tables.

```text
govkit pii-scan [-h] [--sheet SHEET] [--table TABLE] [--out OUT] [--no-report]
                [--allow COLUMN] [--fail-on {none,direct,sensitive,quasi,any}]
                [--truth TRUTH]
                path [path ...]
```

| Argument | Meaning |
|---|---|
| `path` | CSV, TSV, Excel, Parquet, DuckDB or SQLite files |
| `--sheet` SHEET | Excel sheet name (default: the first sheet) |
| `--table` TABLE | table name inside a DuckDB or SQLite file |
| `--out` OUT | folder for the reports (default: outputs/pii) |
| `--no-report` | print the findings only |
| `--allow` COLUMN | a column reviewed and cleared for release (repeatable) |
| `--fail-on` {none,direct,sensitive,quasi,any} | exit with status 1 if this kind of personal information is found (default: none) |
| `--truth` TRUTH | score the scan against a synthetic truth .json file |

## govkit validate-metadata

Check metadata files against the standard.

```text
govkit validate-metadata [-h] [--out OUT] [--strict] [--today TODAY] [--no-report]
                         [--metadata-only]
                         paths [paths ...]
```

| Argument | Meaning |
|---|---|
| `paths` | metadata files, or folders of them |
| `--out` OUT | folder for the reports (default: outputs/metadata) |
| `--strict` | fail on warnings too |
| `--today` TODAY | check dates as of this day (YYYY-MM-DD) |
| `--no-report` | print the checks only |
| `--metadata-only` | check the metadata without reading the data it describes |

## govkit schema

Write the metadata standard as a JSON Schema.

```text
govkit schema [-h] [--out OUT]
```

| Argument | Meaning |
|---|---|
| `--out` OUT | file to write (default: print it) |

## govkit dictionary

Build a data dictionary from a table.

```text
govkit dictionary [-h] [--sheet SHEET] [--table TABLE] [--metadata METADATA] [--out OUT]
                  [--draft-metadata FILE]
                  path
```

| Argument | Meaning |
|---|---|
| `path` | a metadata file, or a data file |
| `--sheet` SHEET | Excel sheet name (default: the first sheet) |
| `--table` TABLE | table name inside a DuckDB or SQLite file |
| `--metadata` METADATA | a metadata file whose descriptions to merge in |
| `--out` OUT | folder for the dictionary (default: outputs/dictionary) |
| `--draft-metadata` FILE | also write a metadata file to fill in |

## govkit quality

Run data quality rules and score the data.

```text
govkit quality [-h] [--rules RULES] [--sheet SHEET] [--table TABLE] [--as-of AS_OF]
               [--out OUT] [--fail-under SCORE]
               path
```

| Argument | Meaning |
|---|---|
| `path` | a metadata file (its rules and data), or a data file |
| `--rules` RULES | a rules file (default: the one the metadata names) |
| `--sheet` SHEET | Excel sheet name (default: the first sheet) |
| `--table` TABLE | table name inside a DuckDB or SQLite file |
| `--as-of` AS_OF | judge dates as of this day (default: the data's date) |
| `--out` OUT | folder for the reports (default: outputs/quality) |
| `--fail-under` SCORE | exit with status 1 if the overall score is below this |

## govkit minimize

Review which personal information is held and why.

```text
govkit minimize [-h] [--sheet SHEET] [--table TABLE] [--metadata METADATA] [--out OUT] path
```

| Argument | Meaning |
|---|---|
| `path` | a metadata file, or a data file |
| `--sheet` SHEET | Excel sheet name (default: the first sheet) |
| `--table` TABLE | table name inside a DuckDB or SQLite file |
| `--metadata` METADATA | the data file's metadata, for purposes and reviews |
| `--out` OUT | folder for the reports (default: outputs/privacy) |

## govkit deidentify

Apply a de-identification plan and check k.

```text
govkit deidentify [-h] [--plan PLAN] [--sheet SHEET] [--table TABLE] [--metadata METADATA]
                  [--out OUT]
                  path
```

| Argument | Meaning |
|---|---|
| `path` | a metadata file, or a data file |
| `--plan` PLAN | the plan (default: the one the metadata names) |
| `--sheet` SHEET | Excel sheet name (default: the first sheet) |
| `--table` TABLE | table name inside a DuckDB or SQLite file |
| `--metadata` METADATA | the data file's metadata (types, formats) |
| `--out` OUT | folder for the output (default: outputs/deidentified) |

## govkit keygen

Create the secret key for pseudonyms.

```text
govkit keygen [-h] path
```

| Argument | Meaning |
|---|---|
| `path` | where to write the key; keep it out of version control |

## govkit pia-draft

Draft a privacy impact assessment worksheet.

```text
govkit pia-draft [-h] [--out OUT] [--today TODAY] metadata
```

| Argument | Meaning |
|---|---|
| `metadata` | the dataset's metadata file |
| `--out` OUT | folder for the draft (default: outputs/pia) |
| `--today` TODAY | date the draft as this day (YYYY-MM-DD) |

## govkit app

Open the web app (needs the app extra).

```text
govkit app [-h] [--port PORT] [--address ADDRESS] [--headless]
```

| Argument | Meaning |
|---|---|
| `--port` PORT | the local port (default: 8501) |
| `--address` ADDRESS | where to listen (default: this computer only; 0.0.0.0 in a container) |
| `--headless` | do not open a browser |

## govkit synth

Generate the synthetic student services data.

```text
govkit synth [-h] [--out OUT] [--rows ROWS] [--seed SEED]
```

| Argument | Meaning |
|---|---|
| `--out` OUT | folder for the data and its truth (default: data/synthetic) |
| `--rows` ROWS | records to make (default: 2500) |
| `--seed` SEED | the same seed makes the same records (default: 2026) |

## govkit download

Fetch the open datasets the full demo uses.

```text
govkit download [-h] [--dataset DATASET] [--out OUT] [--refresh] [--file FILE]
```

| Argument | Meaning |
|---|---|
| `--dataset` DATASET | one dataset key (repeatable) |
| `--out` OUT | folder for the files (default: data/raw) |
| `--refresh` | download again even if saved |
| `--file` FILE | use a file saved by hand (repeatable) |
