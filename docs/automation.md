# Automation

A check that has to be remembered gets skipped. govkit can run where data and metadata change: on a schedule, before a commit, or in a CI pipeline, and it fails loudly when a bar is not met.

## In any scheduler

`govkit run` returns an exit status a scheduler or pipeline can act on:

| Status | Meaning |
|---|---|
| 0 | Every gate passed |
| 1 | A gate failed: metadata errors, a quality score under the bar, or a release that missed its k. The summary says which |
| 2 | govkit could not run: a configuration error, or a file it could not read. The message says what to fix |

The gates are set in the run file:

```yaml
fail_on:
  metadata: errors        # errors, warnings or never
  quality_under: 95       # a score from 0 to 100, or null for no bar
  k_anonymity: true
```

`govkit run` also writes `summary.md` and `summary.json` in its output folder, for a notification or a dashboard to pick up.

## Before a commit: pre-commit hooks

Teams that keep metadata, or data, in a git repository can check every commit with [pre-commit](https://pre-commit.com). Add this to the repository's `.pre-commit-config.yaml`:

```yaml
repos:
  - repo: https://github.com/delowarcse/public-sector-data-governance-toolkit
    rev: v0.1.0
    hooks:
      - id: govkit-metadata
      - id: govkit-pii
```

| Hook | Runs on | Stops the commit when |
|---|---|---|
| `govkit-metadata` | changed `.yaml` files in a `metadata/` folder | a metadata file has errors, checked against the data it describes |
| `govkit-metadata-only` | the same | a metadata file has errors, without reading the data (for repositories that keep data elsewhere) |
| `govkit-pii` | changed CSV, TSV, Excel and Parquet files | a file holds direct identifiers: names, e-mail addresses, phone, health or social insurance numbers, street addresses, or identifiers such as student numbers |

The hooks run on the computer making the commit. Nothing is sent anywhere.

## In GitHub Actions

The repository is also a GitHub Action. In a workflow:

```yaml
name: Data governance
on: [push, pull_request]
jobs:
  govkit:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
      - uses: delowarcse/public-sector-data-governance-toolkit@v0.1.0
        with:
          config: govkit.yaml
```

The Action installs govkit, runs `govkit run --config govkit.yaml`, adds the summary to the workflow run's page, and fails the job when a gate fails.

| Input | Default | Meaning |
|---|---|---|
| `config` | `govkit.yaml` | The run file, relative to the repository root |
| `python-version` | `3.12` | The Python version to use |
| `upload` | `true` | Upload the reports and the catalogue as a workflow artifact |
| `artifact-name` | `govkit-reports` | The artifact's name |

Its outputs are `ok` (`"true"` when every gate passed) and `out` (the folder the reports were written to), for later steps such as publishing the catalogue to GitHub Pages.

!!! warning "Artifacts can be downloaded by anyone who can read the repository"
    Reports quote values from the data (masked where they are personal information, but still values). For data that holds personal information, set `upload: "false"`, or keep the repository private. Better still, keep such data out of GitHub altogether and run govkit where the data already lives.

## In a notebook or script

Every tool is also a Python function:

```python
from govkit import quality, pii
from govkit.io import read_table

table = read_table("data/my_table.csv").frame
print(pii.scan_frame(table, "my table").summary())
report = quality.run_for_metadata("metadata/my_table.yaml")
print(report.score, [r.id for r in report.failed])
```

The [data literacy notebooks](notebooks.md) use the functions this way.
