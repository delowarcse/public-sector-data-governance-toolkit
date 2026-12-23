# A data governance framework

This page describes a simple data governance framework for a small or mid-sized public body: who is responsible for what, who decides, and how a Data Governance Committee can use govkit's reports to keep track. It is an example to adapt, not a standard to adopt as written. Larger organizations will have more roles and more formal processes; the ideas are the same.

## Why have a framework

Most data problems are not technical. A table nobody can explain, a spreadsheet with personal information in a shared folder, two reports that disagree about the same number: each comes from a question nobody was responsible for answering. Governance names who answers each question, and gives them a way to see the state of the data without asking around.

## The roles

| Role | Who it usually is | Responsible for |
|---|---|---|
| **Owner** | A director or manager of the program that collects the data | Being accountable for the dataset: deciding who may use it and for what, approving its classification, accepting its risks |
| **Steward** | Someone in the program who knows the data well | Its meaning and quality day to day: the metadata and data dictionary, the quality rules, answering questions and requests, fixing problems at the source |
| **Custodian** | Information technology services | The systems that hold it: access control, security, backups, and disposal when the retention period ends |
| **Privacy office** | The privacy coordinator or privacy team | Advice on collecting, using and disclosing personal information, privacy impact assessments, and privacy breaches |
| **Records management** | The records officer | Retention schedules, and what happens to data when it is no longer needed |
| **Data users** | Analysts, program staff, researchers | Using data for the purposes it was approved for, and reporting problems they find |
| **Data Governance Committee** | Owners of the main datasets, with the privacy office, records management and IT | Setting standards, deciding questions that cross programs, approving exceptions, and reviewing how governance is working |

One person can hold several roles, and in a small organization often does. What matters is that every dataset has a named owner, steward and custodian. The metadata standard requires them, and records them as roles rather than names, so they survive staff changes.

## Decision rights

Who decides, who must be consulted, and who is told. "Decides" means the decision is theirs to make and to answer for.

| Decision | Decides | Consulted | Told |
|---|---|---|---|
| Adding a dataset to the catalogue | Owner | Steward, custodian | Committee |
| A dataset's security classification | Owner | Privacy office, custodian | Steward |
| Who may access a dataset, and for what | Owner | Privacy office | Custodian, who grants access |
| Collecting a new piece of personal information | Owner | Privacy office | Committee |
| Releasing a dataset as open data | Owner | Privacy office, committee | Steward, custodian |
| Sharing a de-identified copy outside the program | Owner | Privacy office | Committee |
| The quality bar a dataset must meet | Owner | Steward, data users | Committee |
| Accepting a known quality problem (a threshold below 100%) | Owner | Steward | Committee |
| Clearing a column the scanner flags as personal information | Privacy office | Steward | Owner |
| Changing the metadata standard or the run file's gates | Committee | Owners, stewards | Everyone who uses them |
| Retention and disposal | Records management, under the retention schedule | Owner | Custodian |
| Using an AI system with the data | Owner, with the committee for systems that affect people | Privacy office | Committee |

## How the tools support each role

| Role | What govkit gives them |
|---|---|
| Owner | The catalogue page for each of their datasets: classification, quality, personal information, the PIA's status. The draft PIA and the minimization review when personal information is involved |
| Steward | Metadata that is checked against the data, a data dictionary built from the data, quality reports that list failing rows, and the scanner's findings |
| Custodian | The de-identification plan and its record, the key for pseudonyms to look after, and a list of what each dataset holds |
| Privacy office | The scanner's findings, the minimization review, the k-anonymity and diversity results, and a PIA draft that gathers what the metadata already records |
| Committee | The catalogue as a whole and the run summary: one place to see every dataset's state |
| Data users | The catalogue and the data dictionary: what each dataset is, what its fields mean, how complete and current it is |

## The committee's standing report

`govkit run` writes a summary of every dataset (in `outputs/summary.md`) and the catalogue. A committee meeting every quarter can review the same few measures each time:

| Measure | Where it comes from | What it tells the committee |
|---|---|---|
| Datasets whose metadata has no errors | Metadata checks | Whether the catalogue can be trusted |
| Average and lowest quality scores | Quality reports | Where data is not good enough for its purpose |
| Datasets with personal information whose PIA is not complete | Check M016 | Privacy work outstanding |
| Personal information without a stated purpose | Check M014 | Collection that may not be needed |
| Datasets older than their update frequency promises | Check M018 | Data that has gone stale, or a schedule that is wrong |
| Accepted exceptions | Rules with a threshold below 100%, columns cleared after review | Decisions to revisit |

Running govkit on a schedule, or in a pipeline (see [Automation](automation.md)), keeps these figures current between meetings, and the gates in the run file turn the committee's standards into checks that run every time.

## A dataset's life

1. **Proposed.** A program wants to collect, receive or publish a dataset. The owner is named.
2. **Described.** The steward drafts the metadata and dictionary from the data (`govkit dictionary --draft-metadata`) and fills in what only people know: purpose, roles, classification, retention, lineage, field descriptions.
3. **Checked.** The metadata validator and the quality rules run, and the scanner looks for personal information.
4. **Assessed.** If the data holds personal information, the minimization review and the draft PIA go to the privacy office.
5. **Approved.** The owner approves the classification and access, and the release, if any. A de-identified release meets its k-anonymity bar.
6. **Used and monitored.** The dataset appears in the catalogue. Its checks run on a schedule, and problems go back to the steward.
7. **Retired.** At the end of its retention period, records management and the custodian dispose of it as the schedule says, and it leaves the catalogue.

## Starting small

A governance program does not need to cover every dataset on day one. A practical start:

1. Pick five datasets that matter: ones used in reports to the public, or that hold personal information.
2. Name an owner, steward and custodian for each.
3. Write their metadata and a few quality rules, and run govkit on them.
4. Bring the catalogue and summary to the first committee meeting, and agree the gates.
5. Add five more each quarter.

## What this framework is not

It does not replace your organization's policies, its records management program or its privacy program, and it is not legal advice. Public bodies in Alberta work under the [Protection of Privacy Act](https://www.alberta.ca/about-the-protection-of-privacy-act) and the [Access to Information Act](https://www.alberta.ca/access-to-information-act), and under their own policies and retention schedules; the framework is a way to see whether data is being handled the way those already require.
