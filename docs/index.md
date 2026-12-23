# public-sector-data-governance-toolkit

Data governance policies often live in documents that nobody checks against the data. This toolkit, `govkit`, turns them into checks that run: metadata that is validated, data dictionaries built from the data itself, quality rules that score every dataset, privacy checks that find personal information before data is shared, and a catalogue page that shows the state of every dataset at a glance.

It is written for small and mid-sized public bodies, school divisions, municipalities and nonprofits that need practical governance without a commercial catalogue tool, and for the data stewards and privacy offices who work with them.

**[Browse the demo catalogue](demo-catalogue/index.html)**: four datasets, three open and one synthetic, with every check run on them.

## What it does

| Tool | What it answers | Command |
|---|---|---|
| Metadata standard | Is each dataset described: owner, steward, custodian, classification, retention, lineage, licence, fields? Does the description match the data? | `govkit validate-metadata` |
| Data dictionary | What does each column mean, what values does it hold, how complete is it? | `govkit dictionary` |
| Quality rules | Is the data complete, valid, unique, consistent and current enough? | `govkit quality` |
| Personal information scanner | Which columns, and which free-text notes, hold personal information? | `govkit pii-scan` |
| Data minimization review | Is every piece of personal information held for a stated purpose? Could people be singled out? | `govkit minimize` |
| De-identification | Drop, pseudonymize, mask, redact and generalize fields, then check k-anonymity | `govkit deidentify` |
| Draft privacy impact assessment | A worksheet pre-filled from the metadata and the checks, for the privacy office | `govkit pia-draft` |
| Data catalogue | One page per dataset, with search and filters, and a DCAT file for open data portals | `govkit run` |

Everything runs on your own computer, and no tool calls an AI model. The only command that uses the network is `govkit download`, which fetches the demo's open data when you ask it to; nothing you check is ever sent anywhere.

## Where to start

- **Try it:** [Getting started](getting-started.md) installs govkit and runs the demo in about a quarter of a minute.
- **Use it on your data:** [the tutorial](tutorial-own-data.md) describes one of your own tables, adds quality rules and runs every check.
- **Look up an option:** [Configuration](configuration.md) and [Commands](cli.md).
- **For a governance committee:** [the governance framework](governance-framework.md) explains roles and decision rights and what the tools give each role; [the plain-language guide](data-literacy-guide.md) is one page to hand to staff.
- **For privacy offices:** [Privacy by design](privacy.md) explains how the scanner and de-identification work and what they do not cover.
- **The evidence:** [Results](results.md) has every number the code produced, and how to reproduce it.

govkit is a set of tools, not legal advice. Decisions about collecting, using and disclosing personal information belong to your organization and its privacy office, under the laws that apply to it, such as Alberta's [Protection of Privacy Act](https://www.alberta.ca/about-the-protection-of-privacy-act) and [Access to Information Act](https://www.alberta.ca/access-to-information-act).
