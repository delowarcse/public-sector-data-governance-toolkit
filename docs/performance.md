# Performance and limits

govkit reads each table into memory with pandas, keeping every value as text, and does all its work on one computer. That keeps it simple to install and to run anywhere, including on a laptop with no network connection, and it sets the limits below.

## Measured times

Each tool timed on its own, on synthetic student records (25 columns, one of them free-text case notes) generated in memory, so the times are the tools' own and not the time to read a file:

| Rows | Size in memory | Scan | Dictionary | Quality rules | De-identify |
|---|---|---|---|---|---|
| 10,000 | 5 MB | 4.2 s | 4.3 s | 0.6 s | 2.6 s |
| 50,000 | 25 MB | 10.8 s | 12.4 s | 1.2 s | 7.9 s |
| 200,000 | 102 MB | 46.3 s | 40.5 s | 3.1 s | 27.1 s |

Whole runs, where `govkit run` does every check on every dataset and builds the catalogue:

| Run | Rows in all | Time | Peak memory |
|---|---|---|---|
| `govkit demo`: four small datasets, including generating the synthetic records and a key | 3,336 | 11 s | 117 MB |
| The three full open datasets (`examples/full/govkit.yaml`) | 19,768 | 8.5 s | 140 MB |
| The demo with 200,000 synthetic records in place of its 2,500 | 200,836 | 1 min 42 s | 648 MB |

Measured on December 22, 2026 on a desktop with an Intel Core i7-6700 (3.4 GHz) and 32 GB of memory, running Windows 10 and Python 3.12.7. Times vary by a few percent between runs (two runs of the 200,000-row benchmark scanned in 46.3 and 47.9 seconds) and by more between computers. Peak memory is the most the process held at once.

## Where the time goes

- **The scanner** is the slowest step. It reads every cell of every column it has not classified as a whole, so its time grows with the amount of free text: a table of codes, counts and dates scans far faster than one with case notes. The 17,112-row child care file, which has no free text, scans in about 2 seconds.
- **One scan per run.** In `govkit run`, each table is scanned once, and the metadata check, the dictionary, the minimization review and the PIA draft reuse the result. Timed on its own, the dictionary includes a scan, which is why its column above is close to the scan's; in a run it adds only the profiling.
- **De-identification** applies the plan, then searches for k: each step coarsens one quasi-identifier and counts the groups again. Redacting free text reads the notes again, and the release is scanned once more at the end.
- **Quality rules** are quick: pandera runs all of a dataset's rules in one pass.

## Limits, and what to do about them

- **Memory.** A table is held in memory as text, along with working copies during the checks. Memory grows with the size of the table: the run with 200,000 synthetic records, a 67 MB CSV file, peaked at 648 MB, about ten times the size of the file. Leave room for that and for the other programs on the computer.
- **Very large tables.** For millions of rows, check a random sample, or one part at a time (a month, a region). A sample estimates each rule's pass rate well but can miss a defect in a handful of rows, so check the full table for the rules that matter most, and scan all of the free text before a release.
- **Database tables are read whole.** `--table` reads every row of a DuckDB or SQLite table. For a large table, create a view or a sample table first and point govkit at that.
- **One computer, one process.** govkit uses one processor core and no cluster. It suits the datasets of a program or a small organization, not a data lake.
- **The catalogue** is a folder of static pages with no server, user accounts or access control, so it suits a shared drive or a static web host.

## Reproduce

```bash
python scripts/benchmark.py                      # the first table
govkit demo                                      # the demo run
govkit download                                  # the full open datasets, then:
govkit run --config examples/full/govkit.yaml
```

For the 200,000-record run, lay out the demo, replace its synthetic records, and run it again:

```bash
govkit demo --out big
govkit synth --rows 200000 --out big/data/synthetic
govkit run --config big/govkit.yaml
```

[Results](results.md) has the timings `scripts/results.py` measures alongside the other results.
