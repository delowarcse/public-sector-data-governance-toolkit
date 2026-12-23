# Privacy by design

govkit has four privacy tools. They answer, in order, the questions a privacy office asks before data is shared:

1. **What personal information is in this data?** The scanner (`govkit pii-scan`).
2. **Is all of it needed, and could people be singled out?** The minimization review (`govkit minimize`).
3. **What would a safer copy look like?** De-identification with a k-anonymity check (`govkit deidentify`).
4. **What does the privacy impact assessment need to cover?** A draft worksheet (`govkit pia-draft`).

All four run on your own computer. None of them sends data anywhere, calls an online service, or uses an AI model. Reports show masked values (`(***) ***-**12`, `T2Y ***`), never the values themselves.

These tools support people's judgement; they do not replace it. Whether personal information may be collected, used or disclosed is decided by your organization and its privacy office under the laws that apply to it. For Alberta public bodies those include the [Protection of Privacy Act](https://www.alberta.ca/about-the-protection-of-privacy-act) (POPA) and the [Access to Information Act](https://www.alberta.ca/access-to-information-act) (ATIA), which replaced the Freedom of Information and Protection of Privacy Act in June 2025. Nothing here is legal advice, and nothing govkit produces says that a use or a release is lawful.

## The scanner

```bash
govkit pii-scan data/my_table.csv
govkit pii-scan data/*.csv --fail-on direct      # exit 1 if any direct identifier is found
govkit pii-scan data/my_table.csv --allow Postal_Code   # a column reviewed and cleared
```

### What it looks for

| Kind | Category | How it is recognized |
|---|---|---|
| Person's name | direct | Column names (`first_name`, `guardian_name`); in values and text, a first name from a list of 7,092 names given to at least 20 babies born in Alberta from 1980 to 2025, followed by a capitalized surname; a title (Mr., Ms., Dr.) and a name; or a name after a cue such as "spoke with" or "mother" |
| E-mail address | direct | The shape of an address |
| Phone number | direct | North American numbers with separators or brackets; ten bare digits only with an Alberta area code or a word such as "phone" or "cell" nearby |
| Alberta personal health number | direct | Five digits, a hyphen and four digits; or nine digits after "PHN", "ULI", "AHCIP" or "health number" |
| Social insurance number | direct | Nine digits in groups of three, or after "SIN", that pass the check-digit test SINs use |
| Street address | direct | A number, one to three words and one of 26 street types (Street, Avenue, Crescent, Trail and others, or their abbreviations), with an optional quadrant such as NW |
| Identifier | direct | Column names such as `student_id` or `client_number` |
| Postal code | quasi | Canadian postal code format |
| Date of birth | quasi | Column names; in text, a date within a few words after "DOB", "born" or "date of birth" |
| Gender | quasi | Column names (`gender`, `sex`) |
| Sensitive | sensitive | Column names that suggest health, disability, ethnicity, religion and the like |

**Direct** identifiers name a person on their own. **Quasi**-identifiers do not, but a few of them together can: date of birth, gender and postal code single out every one of the 2,500 records in the demo's synthetic data. **Sensitive** information is the kind whose disclosure does the most harm.

The scanner works in two passes. First it classifies each whole column from its name and its values. Then it reads every column that was not classified as free text, cell by cell, so a phone number typed into case notes is found as well as a phone number column.

### How well it works

On the synthetic student records, where every planted item is known, the scanner found all 12 personal information columns and every one of the 1,964 to 2,021 items planted in the case notes, for each of five seeds, with no false positives. On three open datasets that hold no personal information, it flagged 19 of 46,740 cells in the school enrolment file (schools named after people, such as "Dr. Gladys McKelvie Egbert School") and the business addresses, postal codes and phone numbers of licensed child care programs. [Results](results.md) has every figure.

Those figures flatter the scanner, in two ways. The synthetic notes were written by the same person who wrote the patterns, and the rules for organization names were tuned while looking at the open files. Expect lower recall and more false positives on other data.

### What it can miss

- Names in free text written in capitals or lower case, unless they follow a cue; names not in the list (many names from outside Alberta's birth records); surnames on their own.
- Street addresses that do not start with a number ("Box 357", "the yellow house on Main").
- Identifiers in formats it does not know, such as a program's own client numbers in free text.
- Health conditions, disabilities and other sensitive facts written in prose ("has been anxious since the accident"). The scanner flags sensitive columns by their names only.
- Personal information in images, PDFs or attachments, which it does not read.

So a clean scan does not prove a table holds no personal information. When a release depends on it, read a sample of the free text too.

### Reviewed columns

Some columns look like personal information and are not: a licensed program's business address, a school named after a person. After review, mark the field in the metadata with `personal_information: none` and a note saying who reviewed it and why, or pass `--allow`. The scanner then leaves it out, and the catalogue shows that it was reviewed.

## The minimization review

```bash
govkit minimize metadata/student_services.yaml
```

Collecting only what a purpose needs is a core privacy principle. The review lists every field that holds personal information with the purpose the metadata records for it, and points out:

- fields with no recorded purpose;
- several fields kept for the same purpose (do you need the guardian's name, phone and e-mail, or would one way of reaching them do?);
- how many records are unique on their quasi-identifiers, the share that could be singled out by someone who knows those details about a person;
- personal information found inside free text.

## De-identification

```bash
govkit keygen keys/pseudonym.key                 # once, if the plan pseudonymizes
govkit deidentify metadata/student_services.yaml
```

### The de-identification plan

A plan is a YAML file that says what happens to every field before data leaves the program. It is also the record of what was done, for the privacy office:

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
```

| Key | Default | Meaning |
|---|---|---|
| `purpose` | required | Who receives the data, and what for |
| `key_file` | none | The secret key for pseudonyms, relative to the plan. Needed only if a field is pseudonymized |
| `quasi_identifiers` | none | Fields an outsider could match against other sources. Each must be kept or generalized |
| `sensitive` | none | Fields whose values must not be learnable from a group |
| `k` | 5 | Every combination of quasi-identifier values must be shared by at least k records (2 or more) |
| `max_suppression` | 0.05 | The largest share of records that may be left out to reach k |
| `default` | none | What happens to fields the plan does not name: `keep` or `drop`. Leave it out, the safest choice, and every field must be named |
| `fields` | required | One entry per field |

The actions:

| Action | What it does |
|---|---|
| `keep` | Unchanged |
| `drop` | Left out |
| `pseudonymize` | Replaced by a keyed pseudonym such as `P-16810bbdafb7`. The same input always gets the same pseudonym, so a student's referrals stay linked |
| `mask` | Shape kept, content hidden: `***-***-0199` |
| `redact` | Personal information found in free text replaced by its kind: "Left a message for [PERSON_NAME] at [PHONE]" |
| `{generalize: <level>}` | Made coarser. Dates: `month`, `year`, `5 years`, `10 years`. Postal codes: `fsa` (the first three characters), `2 characters`, `1 character`. Numbers: `band of 5`, `band of 10`, `band of 20` |

Any action can take `rename: <new name>`, so `date_of_birth` generalized to its year can be released as `birth_year`.

### How it works

1. The plan is checked: every field must be named (or a default given), quasi-identifiers and sensitive fields must exist and be kept or generalized, and generalization levels must suit the field.
2. Each action is applied.
3. **k-anonymity.** govkit groups the records by their quasi-identifier values and counts each group. If too many records sit in groups smaller than k, it coarsens the quasi-identifier with the most distinct values by one step (the greedy search of Sweeney's Datafly algorithm) and counts again, until the records left in small groups are few enough to leave out (at most `max_suppression` of them). It reports each step, the groups, the records suppressed, and a precision score: how much detail the generalization kept, from 100% (none lost) down.
4. **Diversity.** For each sensitive field, it counts the records that sit in groups where everyone has the same value. k-anonymity stops someone matching a record; it does not stop them learning a sensitive value that a whole group shares.
5. **A second scan.** The output is scanned again, to confirm no direct identifier is left and to count what remains in redacted text.

On the demo's 2,500 synthetic records, the plan above meets k = 5 after coarsening postal codes to two characters and birth years to five-year bands, leaving out 78 records (3.1%). Nineteen released records sit in groups that share one support category: the report points them out, because k-anonymity alone does not protect them.

If k cannot be met within `max_suppression`, govkit writes no data file and exits with status 1, so a release that misses its bar cannot be shared by mistake.

### Pseudonyms and the key

A pseudonym is a keyed hash (HMAC-SHA256) of the original value, shortened to 12 hexadecimal characters. Without the key it cannot be reversed or recomputed; with the key and a list of original identifiers, anyone can link the pseudonyms back to people. So:

- `govkit keygen` creates a random 256-bit key (written as 64 hexadecimal characters), and refuses to overwrite an existing one, since a new key would break the links between releases;
- keep the key with the data custodian, never with the release, and never in version control;
- treat pseudonymized data as personal information, because someone holds the means to re-identify it.

### What de-identification does not cover

- **k counts records, not people.** When a person has several records, a group of k records can hold fewer than k people. Count people per group before release.
- **Other data.** k-anonymity protects against matching on the quasi-identifiers named in the plan. Fields left out of that list, or data released elsewhere, can still be combined.
- **Repeated releases.** Two releases of the same data with different generalizations can be compared to narrow a group down.
- **Small populations.** In a small community even coarse values can point to a person.
- **Free text.** Redaction removes what the scanner finds, and the scanner can miss things. Read a sample of the text before release.

De-identified data is safer, not anonymous. Whether a de-identified release may be shared is a decision for your privacy office.

## The draft privacy impact assessment

```bash
govkit pia-draft metadata/student_services.yaml
```

A privacy impact assessment (PIA) looks at how a program collects, uses and discloses personal information and how the risks are managed. In Alberta, the [Office of the Information and Privacy Commissioner](https://oipc.ab.ca/legislation/popa/) publishes a PIA template and guidance for public bodies under POPA.

The draft collects what govkit already knows into eleven sections: the program and data, purpose and authority, the personal information held, minimization, use and disclosure, accuracy, safeguards, retention and disposal, the de-identified release, risks and mitigations, and sign-off. It fills in what the metadata and the checks say, and asks the questions only the program can answer.

The risks it raises come from the checks: direct identifiers held, personal information in free text, health or social insurance numbers, sensitive information, records that can be singled out, fields without a purpose, several fields serving one purpose, quality rules on personal information that fall short, disclosure outside the program, a release that misses its k, and groups that share a sensitive value.

The draft says at the top, in bold, that it is a draft and not legal advice. It is a starting point that saves the privacy office from re-typing what the metadata already holds. The assessment itself is theirs.
