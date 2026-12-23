# Quality rules

"Is this data good enough?" depends on what it is for, so govkit does not decide it for you. You write down what good enough means, as rules, and govkit checks every rule against every row and reports the result in a form people can act on: which rule, how many rows, which rows, and an example of each problem.

```bash
govkit quality metadata/child_care.yaml                  # the dataset's rules and data
govkit quality data/my_table.csv --rules rules/my.yaml   # a table without metadata
govkit quality metadata/child_care.yaml --fail-under 95  # exit 1 when the score is lower
```

## Five dimensions

Every rule belongs to one dimension of data quality:

| Dimension | The question it asks | Example rule |
|---|---|---|
| Completeness | Is everything filled in that should be? | Every program has a licensed capacity |
| Validity | Do values have the right form? | Postal codes look like T5K 2J1 |
| Uniqueness | Is each thing recorded once? | No two rows share a record id |
| Consistency | Do related values agree? | A service ends on or after the day it starts |
| Timeliness | Is the data recent enough? | The newest inspection is no more than 45 days older than the file |

## Rules from the metadata

With `from_metadata: true` (the default), the metadata gives rules for free, so nothing is written twice:

| Metadata says | Rule | Example id |
|---|---|---|
| `required: true` | the field is filled in (completeness) | `Capacity.filled` |
| `type: integer`, `number`, `boolean` or `date` | values have that type (validity) | `Capacity.type` |
| `allowed_values: [...]` | values are among them (validity) | `Type_of_Program.allowed` |
| `unique: true` | no two rows share a value (uniqueness) | `record_id.unique` |

In the demo, 26 written rules and 117 rules from the metadata give 143 rules over four datasets.

## Writing rules

A rules file lists the rules for one dataset. Every rule has an `id`, a `dimension`, a `check`, and a `description` written for the people who will read the report:

```yaml
from_metadata: true
rules:
  - id: postal-code-alberta
    dimension: validity
    check: pattern
    description: Postal codes are Alberta postal codes (T, then digit-letter digit-letter-digit).
    column: Postal_Code
    pattern: "T[0-9][ABCEGHJ-NPRSTV-Z] ?[0-9][ABCEGHJ-NPRSTV-Z][0-9]"
  - id: capacity-filled
    dimension: completeness
    check: not_null
    description: Every program has a licensed capacity.
    column: Capacity
    threshold: 0.99
```

### The fourteen checks

| Check | Passes when | Needs |
|---|---|---|
| `not_null` | the value is filled in (the field's `missing_values` count as empty) | `column` |
| `unique` | no other row has the same value, or the same combination of values | `column` or `columns` |
| `allowed_values` | the value is one of a list | `column`, `values` |
| `pattern` | the whole value matches a regular expression | `column`, `pattern` |
| `between` | a number or date is within bounds | `column`, `min` and/or `max` |
| `type` | the value is an `integer`, `number`, `boolean` or `date` (with `format` for dates written another way) | `column`, `type` |
| `compare` | one column compares with another, such as `service_end >= service_start` | `left`, `op` (`==`, `!=`, `<`, `<=`, `>`, `>=`), `right` |
| `required_if` | a column is filled in whenever a condition holds | `column`, `when` |
| `empty_if` | a column is empty whenever a condition holds | `column`, `when` |
| `determines` | each value of a key goes with one value of another column, such as one name per school code | `key`, `column` |
| `row_sum` | a total equals the sum of its parts in the same row | `columns`, `total` |
| `matches_totals` | sums by a key equal another dataset's figures, such as school enrolment added up by authority against the authority file | `key`, `columns`, `other` (that dataset's metadata file), `other_key` |
| `freshness` | the newest date is no more than `max_age_days` older than the data's date | `column`, `max_age_days` |
| `not_future` | no date is after the data's date | `column` |

A condition (`when`) names a column and one of `equals: value`, `in: [values]` or `filled: true/false`.

`templates/quality-rules.yaml` has an example of every check.

### Thresholds and severity

- `threshold` is the share of rows that must pass, from 0 to 1. The default, 1, means every row. A lower threshold records a known, accepted shortfall: `threshold: 0.99` says up to 1% of programs may lack a capacity, and the report still shows exactly which ones do.
- `severity: warning` shows a rule that falls short as a warning rather than a failure. Its score still counts.

### Dates

Timeliness and future-date rules need a "today". By default it is the date the data was last updated (the metadata's `modified`), not the day the check runs, so a report can be reproduced later. Set `as_of` in the rules file, or `--as-of` on the command line, to judge as of another day.

## Scores

- A rule's score is the share of the rows it applies to that pass. Rows a rule does not apply to are not counted: a postal code pattern applies only to rows that have a postal code (the `not_null` rule covers the empty ones), and `required_if` applies only to rows where its condition holds.
- A dimension's score is the average of its rules' scores, from 0 to 100.
- The overall score is the average of the dimensions that have rules.

A rule that cannot run, because a column it names is not in the data, scores 0 and is reported as "could not run" with the reason.

A score is a summary, not a verdict. The demo's synthetic student records score 99.72, and behind that score are 30 students with no postal code, 7 closed referrals with no end date and 5 birth dates in the future. If the data were used to plan bus routes, the 30 missing postal codes would matter more than the score suggests. The report lists the rules that fall short first, each with its failing rows, so the conversation can be about those.

## The report

`govkit quality` writes the report as Markdown, HTML and JSON. Each rule's result is written out in words (pass, warn, fail or could not run) as well as shown in colour, so reading it does not depend on seeing colour. The JSON report lists up to 50 failing row numbers for each rule, for whoever fixes the data at its source.

## How it works

Each rule becomes a [pandera](https://pandera.readthedocs.io/) check, and pandera runs them all on the table in one pass. The rule file is checked when it is loaded: a rule missing what its check needs, an unknown check, a regular expression that does not compile, or two rules with the same id are reported before anything runs.
