# The data catalogue

`govkit run` ends by building a catalogue: a small static website with one page per dataset, generated from the metadata files and the results of every check. It needs no server or database. Copy the folder to any web server, a shared drive or GitHub Pages, and it works.

**[Browse the demo catalogue](demo-catalogue/index.html)**

![The catalogue's front page](img/catalogue-index.png)

## The front page

- Four figures at a glance: datasets, fields described, quality rules run, and how many datasets have metadata with no errors.
- A search box (titles, descriptions and keywords) and filters for classification and theme.
- A card for each dataset: its title and description, publisher, how often it is updated, its classification and access, a mark if it holds personal information, its quality score, the result of its metadata checks (in words and with a symbol as well as in colour), and how many fields and rows it has.

The page follows the reader's light or dark setting.

## A dataset's page

![A dataset's page in the catalogue](img/catalogue-dataset.png)

Each dataset has a page with:

- **About this dataset**: publisher, contact, owner, steward and custodian, theme and keywords, licence, how often it is updated, the period and area covered, language, landing page and download link, retention and lineage, under the title, description, classification and access;
- **Personal information**: the fields that hold it, their kind and purpose, the dataset's purpose and legal authority, and the status of the privacy impact assessment;
- **Data quality**: the score by dimension, and every rule with its result;
- **Metadata checks**: anything the validator found, with where to fix it;
- **Data dictionary**: every field, with its description, type, values, missing share and an example.

## What the catalogue does not show

A catalogue is read by more people than the data, so for datasets that are not public:

- examples of values are left out of the dictionary;
- value summaries of fields that hold personal information are replaced by the allowed values, or by "not shown: personal information". A summary such as a date range can itself reveal something about a person.

The catalogue lists every dataset it is given, protected ones included. Publish it only where everyone who can see it may know that those datasets exist. To publish an open data catalogue, run it on the metadata of open datasets only, with a separate run file.

## The DCAT file

`catalogue.jsonld` describes every dataset in [DCAT](https://www.w3.org/TR/vocab-dcat-3/), the vocabulary open data portals use to exchange catalogues. Set `base_url` in the run file to the address the catalogue will be published at, and the file's links will point there. See [the metadata standard](metadata-standard.md#dcat-output) for the fields it carries.
