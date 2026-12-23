# Adoption plan

How this toolkit is meant to reach the people it is for, and how to tell whether it does.

## Who it is for

| Users | What they would use it for |
|---|---|
| **Data stewards in small and mid-sized public bodies** (municipalities, school divisions, agencies) | Describing their datasets once, with an owner, steward and purpose, and keeping the description honest as the data changes. Getting a quality report they can act on, row by row. Building a catalogue page without buying a product. |
| **Privacy coordinators and privacy offices** | Scanning a table before it is shared or published, to see what personal information it really holds, free text included. Getting the minimization review and k-anonymity results as evidence for a privacy impact assessment. Starting a PIA from a draft instead of a blank page. |
| **Open data teams** | Checking that a dataset holds no personal information before release, that its metadata is complete and current, and exporting DCAT for the portal. Running the checks in CI so a bad file never goes out. |
| **Nonprofits that hold client data** | A free, offline way to see what personal information they hold and why, to de-identify data before sharing it with funders or researchers, and to document their practices. |
| **Data literacy trainers** | The three notebooks and the one-page guide as ready-made session material, on real Alberta data. |
| **Data governance committees** | The catalogue and run summary as a standing report, and the governance framework as a starting point for roles and decision rights. |

## Getting it in front of them

1. **Release** version 0.1.0 on PyPI and GitHub, with a DOI from Zenodo so reports and papers can cite it.
2. **Announce** on LinkedIn with a short screen recording: the demo catalogue, a scan finding personal information in case notes, and a de-identified release meeting k = 5.
3. **Share** in communities where the users are: Alberta and Canadian open data groups, municipal data and GIS networks, records and information management associations, privacy professional groups, and data literacy networks.
4. **Offer it** to one or two real organizations, such as a nonprofit, a municipality or a school division, to try on their own data with my help, and record what they find hard as GitHub issues.
5. **Write** one short article explaining the approach: governance policies turned into checks that run, with the results on Alberta open data, including the gap found between the child care dataset's portal record and its newest file.

## Signals to watch

- Installs: PyPI downloads.
- Interest: GitHub stars, forks and watchers.
- Use: issues and questions opened by people other than the author, pull requests, and organizations that say they use it.
- Citations of the Zenodo DOI.
- Reuse of the templates and notebooks in training sessions.

Feedback from real users goes into GitHub issues, and the next release is planned from them.
