# Results

Every number on this page was computed by `python scripts/results.py --out docs/results.md --perf` with govkit 0.1.0 on 2026-12-22. Checks that depend on the date are judged as of 2026-12-22, the date pinned in the demo's run file.

## Personal information scanner

### Recall on synthetic data

Each seed generates 2,500 synthetic student records with personal information in 12 whole columns and planted inside free-text case notes at known positions. A planted item counts as found when the scanner reports the same type over an overlapping span.

| Seed | Columns found | Items planted in notes | Found | Recall | Flagged but not planted | Other columns flagged |
|---|---|---|---|---|---|---|
| 2026 | 12 of 12 | 1,967 | 1,967 | 100.0% | 0 | 0 |
| 2027 | 12 of 12 | 2,021 | 2,021 | 100.0% | 0 | 0 |
| 2028 | 12 of 12 | 1,964 | 1,964 | 100.0% | 0 | 0 |
| 2029 | 12 of 12 | 1,995 | 1,995 | 100.0% | 0 | 0 |
| 2030 | 12 of 12 | 1,986 | 1,986 | 100.0% | 0 | 0 |

By type, all five seeds together:

| Type | Planted | Found |
|---|---|---|
| DATE_OF_BIRTH | 508 | 508 |
| EMAIL | 637 | 637 |
| HEALTH_NUMBER | 797 | 797 |
| PERSON_NAME | 4,385 | 4,385 |
| PHONE | 1,889 | 1,889 |
| POSTAL_CODE | 626 | 626 |
| SIN | 465 | 465 |
| STREET_ADDRESS | 626 | 626 |

### Flags on open data that holds no personal information

The three open datasets describe schools, school authorities and licensed child care programs: nothing in them is personal information about an individual, so every flag is a false positive. Reviewed columns are those the demo metadata marks `personal_information: none` after review; the scanner leaves them out once marked.

| Dataset | Rows | Filled cells | Columns flagged | Flagged cells | Share | Items flagged in text | Flagged after review |
|---|---|---|---|---|---|---|---|
| school_enrolment (full file) | 2,337 | 46,740 | none | 28 | 0.06% | 28 | 0 |
| authority_enrolment (full file) | 319 | 5,742 | none | 0 | 0.00% | 0 | 0 |
| child_care (full file) | 17,112 | 261,845 | Program_Address (STREET_ADDRESS), Postal_Code (POSTAL_CODE), Phone_Number (PHONE) | 51,336 | 19.61% | 0 | 0 |

The flags in the school file are school names that contain a person's name, such as "Aboriginal Head Start - St. Francis Site"; "Alix (Mirror and Alix Central)"; "Bear Canyon Hutterite Colony"; "Ben Calf Robe - St. Clare Catholic Elementary/Junior High School". The child care columns are the business addresses, postal codes and phone numbers of licensed programs: the right kind of value, but not about a person. The scanner's rules for organization names (a capitalized name followed by School, Centre, Society and similar words is not a person) were tuned while looking at these files, so the rates above are optimistic for other data.

## Metadata

The demo's four metadata files, checked as of 2026-12-22:

| Dataset | Result | Errors | Warnings | Checks raised |
|---|---|---|---|---|
| authority-enrolment-2025-2026 | pass | 0 | 0 | - |
| child-care-programs-2026-09 | pass | 0 | 0 | - |
| school-enrolment-2025-2026 | pass | 0 | 0 | - |
| student-services-synthetic | pass | 0 | 4 | M006 fields.service_type; M007 fields.postal_code; M008 fields.record_id; M016 personal_information.pia |

## Data quality

### Demo catalogue (samples)

| Dataset | Rows | Rules | Score | Rules short of their threshold |
|---|---|---|---|---|
| authority-enrolment-2025-2026 | 12 | 37 | 100.0 | - |
| child-care-programs-2026-09 | 690 | 33 | 99.97 | - |
| school-enrolment-2025-2026 | 134 | 41 | 100.0 | - |
| student-services-synthetic | 2,500 | 32 | 99.72 | record_id.unique (12 of 2,500); postal_code.filled (30 of 2,500); service_type.allowed (9 of 2,500); postal-code-format (12 of 2,470); birth-date-not-future (5 of 2,500); school-age (5 of 2,500); end-after-start (10 of 477); closed-has-end-date (7 of 484) |

### Full open datasets

| Dataset | Rows | Rules | Score | Rules short of their threshold |
|---|---|---|---|---|
| school-enrolment-2025-2026 | 2,337 | 41 | 100.0 | - |
| authority-enrolment-2025-2026 | 319 | 37 | 100.0 | - |
| child-care-programs-2026-09 | 17,112 | 33 | 99.98 | inspection-date-filled (12 of 17,112); postal-code-alberta (26 of 17,112); remedy-date-plausible (1 of 5,153) |

### Planted quality problems in the synthetic data

The generator plants seven kinds of problem in known rows. Each is caught by exactly the rows planted (a repeated id flags both copies):

| Problem | Rows planted | Rule | Rows failing | Same rows |
|---|---|---|---|---|
| postal_code_missing | 30 | postal_code.filled | 30 | yes |
| postal_code_malformed | 12 | postal-code-format | 12 | yes |
| service_type_capitalization | 9 | service_type.allowed | 9 | yes |
| birth_date_in_future | 5 | birth-date-not-future | 5 | yes |
| service_end_before_start | 10 | end-after-start | 10 | yes |
| closed_without_end | 7 | closed-has-end-date | 7 | yes |
| record_id_repeated | 6 | record_id.unique | 12 | yes |

### Rules

The demo runs 143 rules on its four datasets: 26 written in rules files and 117 derived from what the metadata declares (required, type, allowed values, unique). They use 14 of the 14 kinds of check: allowed_values, between, compare, determines, empty_if, freshness, matches_totals, not_future, not_null, pattern, required_if, row_sum, type, unique.

## Privacy review and de-identification (synthetic records)

- 14 of 25 fields hold personal information; 0 lack a recorded purpose.
- date_of_birth, gender, postal_code together single out 100.0% of the 2,500 records before de-identification.
- The demo plan (k = 5, at most 5% suppressed) met k: the search generalized postal_code to 2 characters; date_of_birth to 5 years, ending at birth_year 5 years, gender exact, postal_area 2 characters. 78 records (3.1%) were suppressed; 72 groups remain, the smallest with 5 records and the average with 33.64. Precision kept: 63%.
- 19 released rows sit in groups where every record has the same support_category (fewest distinct values in a group: 1).
- Rescan of the release: direct identifiers left: none; personal information found in the redacted notes: 0 items.

## Speed

On Intel64 Family 6 Model 94 Stepping 3, GenuineIntel, Windows 10, Python 3.12.7. Timings vary by computer; they show the scale, not a benchmark.

| Task | Time |
|---|---|
| Scan 50,000 synthetic records (25 columns, with notes) | 12.3 s |
| Quality rules on the same 50,000 records | 1.2 s |
| De-identify the same 50,000 records | 8.8 s |
| Scan the child care full file (17,112 rows) | 2.6 s |
