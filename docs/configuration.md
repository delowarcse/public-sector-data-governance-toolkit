# Configuration

govkit reads four kinds of YAML file. Each is checked when it is loaded, and a mistake is reported with where it is and what to do, for example `fields[3].type (postal_code): must be one of: string, integer, number, boolean, date, category or identifier`. Unknown keys are refused, so a typo such as `clasification` is reported rather than ignored.

| File | What it says | Reference |
|---|---|---|
| `govkit.yaml` | Which datasets to check, which steps to run, when a run fails | below |
| `metadata/<dataset>.yaml` | What a dataset is, who is responsible for it, and every field | [Metadata standard](metadata-standard.md) |
| `rules/<dataset>.yaml` | The quality rules for one dataset | [Quality rules](quality-rules.md) |
| `deid/<dataset>.yaml` | What happens to each field before data leaves the program | [Privacy by design](privacy.md#the-de-identification-plan) |

The `templates/` folder (and the folder `govkit init` creates) has a blank copy of each, with every option explained in comments.

Paths inside a file are relative to that file, so a project can be moved or copied as a whole.

## The run file: govkit.yaml

```yaml
title: Data catalogue
description: Datasets held by the Example Regional Data Office.
metadata: [metadata]
out: outputs
today: 2026-12-31
data_paths:
  child-care-programs-2026-09: ../data/raw/child_care.csv
steps: [validate, dictionary, quality, pii, minimize, deidentify, pia, catalogue]
base_url: https://data.example.org/catalogue/
fail_on:
  metadata: errors
  quality_under: 95
  k_anonymity: true
```

| Key | Default | Meaning |
|---|---|---|
| `title` | `Data catalogue` | The catalogue's title |
| `description` | empty | A sentence under the title |
| `metadata` | `[metadata]` | Metadata files, or folders of them (every `.yaml` and `.yml` file inside, subfolders included) |
| `out` | `outputs` | Where the reports and the catalogue go |
| `today` | the current date | Judge staleness and future dates as of this day, so a run can be reproduced exactly |
| `data_paths` | none | Point a dataset, by its id, at another copy of its data, such as the full file instead of a sample. Metadata and rules stay the same |
| `steps` | all eight | The steps to run, from `validate`, `dictionary`, `quality`, `pii`, `minimize`, `deidentify`, `pia` and `catalogue`. The privacy steps run only for datasets that declare personal information or in which the scanner finds some; `deidentify` only for datasets whose metadata names a plan |
| `base_url` | empty | Where the catalogue will be published, used for links in its DCAT file |
| `fail_on.metadata` | `errors` | Fail the run on metadata `errors`, on `warnings` too, or `never` |
| `fail_on.quality_under` | none | Fail the run when any dataset's quality score is under this number (0 to 100) |
| `fail_on.k_anonymity` | `true` | Fail the run when a de-identified release misses its k |

Run it with:

```bash
govkit run                         # reads govkit.yaml in this folder
govkit run --config other.yaml     # another run file
govkit run --out reports --today 2026-12-31
```

A failed gate makes `govkit run` exit with status 1, and the summary says which gate failed and why. Errors in the configuration itself exit with status 2.

## Editor support

The metadata standard is also available as a JSON Schema, which editors such as VS Code can use to complete keys and flag mistakes as you type:

```bash
govkit schema --out metadata.schema.json
```

## Environment

govkit reads no environment variables and needs no credentials. It does not use the network, except `govkit download`, which fetches the demo's open datasets from open.alberta.ca when you ask it to.
