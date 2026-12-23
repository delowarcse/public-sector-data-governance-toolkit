# The web app

The web app shows each tool on a page, for people who would rather click than type commands. It opens on the demo catalogue, and each page can also take a file you upload.

```bash
pip install -e ".[app]"      # in a copy of the code; see Getting started
govkit app
```

The app listens only on your own computer (`127.0.0.1`) unless you choose otherwise with `--address`. In a Docker container, which needs `--address 0.0.0.0`, the image's default command already sets it. `govkit app` also turns off the usage statistics Streamlit collects by default, so the app sends nothing to Streamlit.

## The pages

| Page | What it shows |
|---|---|
| Overview | Every dataset in the demo catalogue: classification, rows, metadata result, quality score, personal information, de-identified release |
| Find personal information | The scanner's findings for a dataset or an uploaded file, with masked examples |
| Data dictionary | The dictionary, from the metadata where there is some, and drafted from the data where there is not |
| Data quality | The score by dimension, then every rule: failures first, then warnings, then passes |
| De-identify | The demo plan applied to the synthetic records, with controls for k, the suppression limit and the quasi-identifiers, so you can see how each changes the result |
| Draft PIA | The draft privacy impact assessment for the synthetic records |

![The overview page](img/app-overview.png)

![The de-identification page](img/app-deidentify.png)

## Uploads

An uploaded file (CSV, TSV, Excel or Parquet) is read in the app's memory and never written to disk. Even so, use open or made-up data only in a hosted copy of the app: a hosted app runs on a server you do not control. To check data that holds real personal information, install govkit and run it on your own computer, where nothing is sent anywhere.

## The hosted demo

The same app runs on Streamlit Community Cloud with the demo data, from `app/streamlit_app.py`. Its first visit builds the demo results, which takes about 20 seconds; later visits reuse them.
