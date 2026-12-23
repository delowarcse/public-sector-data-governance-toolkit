# The metadata standard

Every dataset gets one metadata file: a short YAML document that says what the data is, who is responsible for it, how it is classified, how long it is kept, where it came from, and what every field means. The standard is loosely aligned with [DCAT](https://www.w3.org/TR/vocab-dcat-3/), the W3C vocabulary that open data portals use, and with common Government of Canada and Alberta open data practice, and it adds what an internal catalogue needs: roles, classification, retention, lineage and personal information.

A metadata file is checked twice. First against the standard itself: every required key is there and has a sensible value. Then against the data it describes: the columns, types, allowed values and personal information it declares are what the data actually holds. Metadata that has drifted from its data is the most common way a catalogue becomes wrong.

```bash
govkit validate-metadata metadata/                 # every file in the folder
govkit validate-metadata metadata/ --strict        # warnings fail too
govkit validate-metadata metadata/ --metadata-only # do not read the data
```

## An example

The demo's description of the Alberta child care inspections file, with most fields left out:

```yaml
id: child-care-programs-2026-09
title: Licensed child care programs and inspections, September 2026
description: >
  Licensed and approved child care programs in Alberta that were open from
  July to September 2026, with the results of their inspections from April 1,
  2025 to September 30, 2026: one row per inspection. ...
keywords: [child care, day care, inspections, licensing]
theme: Families and children
publisher: Government of Alberta, Education and Childcare
contact:
  name: Data Office, Example Regional Data Office
  email: data-office@example.org
roles:
  owner: Director, Research and Planning
  steward: Data Steward, Community Services Statistics
  custodian: Information Technology Services
classification: public
access: open
contains_personal_information: false
licence:
  name: Open Government Licence - Alberta
  url: https://open.alberta.ca/licence
update_frequency: quarterly
issued: 2016-01-15
modified: 2026-11-03
retention:
  schedule: "DS-01 Reference copies of open data (fictional schedule)"
  period: Until the next quarter's file replaces it
  disposition: destroy
lineage: >
  Downloaded from open.alberta.ca on 2026-12-22 (child-care-open-data-202609.csv),
  values unchanged. The sample keeps every inspection row of 120 programs.
distribution:
  path: ../data/sample/child_care.csv
  format: CSV
quality_rules: ../rules/child_care.yaml
fields:
  - name: Postal_Code
    description: Postal code of the program's address.
    required: true
    personal_information: none
    note: Reviewed, as for Program_Address.
  - name: Remedy_Date
    description: The date by which the program had to fix the non-compliance, as a spreadsheet serial number.
    type: date
    format: excel-serial
    missing_values: ["-"]
```

The publisher, licence and data are real; the contact, roles and retention schedule are made up for the demo, as an organization holding a copy of the data would fill them in. The full files are in `examples/demo/metadata/`, and `templates/metadata.yaml` is a blank copy with every key explained.

## The keys

| Key | Required | What it holds |
|---|---|---|
| `id` | yes | A short, permanent identifier: lower-case letters, digits, `-` and `_` |
| `title`, `description` | yes | A name, and what one row is, what the data covers and what it is for |
| `keywords`, `theme` | yes | At least one keyword, and a broad subject such as Education |
| `publisher` | yes | The organization responsible for the data |
| `contact` | yes | `name` (a team or shared mailbox, which outlasts a person) and `email`; `phone` optional |
| `roles` | yes | `owner`, `steward` and `custodian`, as roles rather than names. See [the governance framework](governance-framework.md) |
| `classification` | yes | `public`, `protected-a`, `protected-b` or `protected-c` |
| `access` | yes | `open` (anyone), `restricted` (approved people) or `internal` (staff) |
| `contains_personal_information` | yes | `true` if any field, or any free text, holds information about an identifiable person |
| `personal_information` | when the above is true | `purpose`, `legal_authority` (as your privacy office states it), `pia` (`status`: `not-started`, `in-progress`, `completed` or `not-required`; `reference` and `date` optional) and `shared_with` |
| `licence` | for open data | `name`, and `url` |
| `update_frequency` | yes | `daily`, `weekly`, `monthly`, `quarterly`, `semiannual`, `annual`, `irregular`, `continuous` or `one-time` |
| `issued`, `modified` | yes | Dates, as YYYY-MM-DD |
| `retention` | yes | `schedule` (the records schedule), `period`, and `disposition`: `destroy`, `archive`, `transfer` or `review` |
| `lineage` | yes | Where the data comes from and what was done to it on the way |
| `distribution` | yes | `path` (relative to the metadata file) or `download_url`; `format`, `sheet` and `table` optional |
| `fields` | yes | One entry per column (below) |
| `landing_page`, `temporal_coverage`, `spatial_coverage`, `language` | no | As in DCAT; `language` defaults to `[en]` |
| `quality_rules`, `deidentification` | no | The dataset's rules file and de-identification plan, relative to the metadata file |
| `extra` | no | Your own keys, kept but not checked |

### Fields

| Key | Required | What it holds |
|---|---|---|
| `name` | yes | The column name, exactly as in the data |
| `description` | yes | What the field means, in plain language |
| `type` | no (default `string`) | `string`, `integer`, `number`, `boolean`, `date`, `category` or `identifier`. An `identifier` names one thing and is never added up |
| `format` | no | For dates written another way: a pattern such as `%d/%m/%Y`, or `excel-serial` |
| `unit` | no | Such as people, dollars or km |
| `allowed_values` | no | The values a category may take. Quote values such as `"TRUE"`, `"no"` and `"null"`, which YAML would otherwise read as true, false or empty |
| `missing_values` | no | Text that means "no value" in this column, such as `"-"` |
| `required`, `unique` | no | Every row must have a value; no two rows may share one |
| `personal_information` | no | The kind of personal information: `PERSON_NAME`, `EMAIL`, `PHONE`, `STREET_ADDRESS`, `POSTAL_CODE`, `DATE_OF_BIRTH`, `HEALTH_NUMBER`, `SIN`, `IDENTIFIER`, `GENDER`, `SENSITIVE`, or `none` once reviewed and cleared |
| `purpose` | for personal information | Why this field is needed |
| `note` | no | Anything a reader should know |

## The checks

| Code | Check | Level |
|---|---|---|
| M001 | The file follows the metadata standard | error |
| M002 | The data it describes can be read, and the rules file and plan it names exist | error (a warning when there is no local copy to read) |
| M003 | Every column in the data is described | error |
| M004 | Every described field is in the data | error |
| M005 | Values match the declared type | warning |
| M006 | Values are among the allowed values | warning |
| M007 | Required fields are filled in | warning |
| M008 | Fields marked unique have no repeats | warning |
| M009 | Columns the scanner finds personal information in are marked | error |
| M010 | Free text with personal information in it is marked | warning |
| M011 | Personal information is declared when present | error |
| M012 | Declared personal information can be found | warning |
| M013 | Purpose, legal authority and PIA are recorded for personal information | error |
| M014 | Every personal information field states its purpose | error |
| M015 | Open or public data holds no personal information | error |
| M016 | The privacy impact assessment is complete | warning |
| M017 | Open data has a licence | error |
| M018 | The data is as current as its update frequency promises | warning |
| M019 | Dates are in order and not in the future | error |
| M020 | Every dataset id is unique | error |

Some notes on how they work:

- **M005 to M008 are warnings**, because a few bad values are a quality problem to fix, not a reason to stop publishing the metadata. The quality report counts them as failing rows.
- **M009 and M011 are errors**: if the scanner finds personal information that the metadata does not declare, the metadata understates the risk. Once a column has been reviewed and cleared, mark it `personal_information: none` with a note, and the scanner leaves it out. That is how the demo handles child care programs' business addresses and phone numbers.
- **M018** allows a quarter of the update period (at least a week) for late publishing: quarterly data is stale after 92 + 23 days.
- **M019** judges "the future" as of `--today`, or the run file's `today`, so results can be reproduced.

## DCAT output

The catalogue writes `catalogue.jsonld`, a DCAT catalogue in JSON-LD with one `dcat:Dataset` per metadata file: title, description, keywords, theme, publisher, contact point, access rights, issued and modified dates, update frequency, language, licence, landing page, spatial and temporal coverage, lineage (as `dct:provenance`) and a distribution. Roles, classification, retention and the field list stay in the catalogue's own pages. Open data portals built on CKAN and similar tools can harvest the DCAT file.
