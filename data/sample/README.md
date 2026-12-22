# Sample data

Small extracts of three open datasets, so the demo and the tests run without a download. `scripts/make_samples.py` cuts them from the full files that `govkit download` fetches; each has a provenance record beside it with the source URL, the licence, the download date, a checksum of the published file and how the sample was drawn.

| File | Rows | Drawn from |
|---|---|---|
| `school_enrolment.csv` | 134 | Every school of 12 school authorities, chosen at random within each kind of authority, from [Student enrolment by school, authority and grade level](https://open.alberta.ca/opendata/student-enrolment-by-school-authority-and-grade-level) (2025/2026, by school) |
| `authority_enrolment.csv` | 12 | The same 12 authorities, from the same dataset (2025/2026, by authority) |
| `child_care.csv` | 690 | Every inspection row of 120 programs chosen at random, from [Child Care Information](https://open.alberta.ca/opendata/childcareinformation) (September 2026) |

All three are published by the Government of Alberta, Education and Childcare, and were downloaded on December 22, 2026. Contains information licensed under the [Open Government Licence - Alberta](https://open.alberta.ca/licence).

Values are exactly as published, apart from removing blank rows and a footnote typed into the enrolment sheets (its text is kept in the provenance record). The child care file's dates are stored as spreadsheet serial numbers and its missing remedy dates as "-": the quality checks report both.

The synthetic student services data is not stored here: `govkit synth` generates it from a seed into `data/synthetic/`.
