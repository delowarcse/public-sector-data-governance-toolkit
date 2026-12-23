# Our data catalogue

This folder was made by `govkit init`. It holds one made-up example dataset,
described and checked the way govkit expects, so that `govkit run` works
from the start. Replace it with your own data one dataset at a time.

## Try it

    govkit run

Then open `outputs/catalogue/index.html`. The quality report for the example
finds the two problems planted in it: a program with no branch, and one
whose end date is before its start date.

## Add one of your own datasets

1. Put the file in `data/` (CSV, Excel, Parquet, or a DuckDB or SQLite table).
2. Draft its metadata and data dictionary from the data:

       govkit dictionary data/my_table.csv --draft-metadata metadata/my_table.yaml

3. Fill in the blanks in `metadata/my_table.yaml`: who owns it, why it is
   kept, its classification, and a description of every field. `govkit run`
   tells you what is still missing.
4. If the data holds personal information, mark each field that does, with
   the purpose it serves. The scanner will point out any you miss.
5. Add quality rules in `rules/` (see `rules/library_programs.yaml` and
   `templates/quality-rules.yaml`), and name the file in the metadata's
   `quality_rules`.

The blank templates in `templates/` list every option, with comments.

## What not to commit

Keep personal information out of version control. Data files that hold it,
`outputs/` (reports can quote values), and any `*.key` file belong only on
the systems approved for them. The `.gitignore` here already leaves out
`outputs/` and keys; add each data file that holds personal information.
