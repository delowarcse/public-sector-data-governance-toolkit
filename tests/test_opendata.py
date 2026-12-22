import json
import urllib.error

import pandas as pd
import pytest

from govkit import opendata


def _enrolment_xlsx(path, key_column):
    rows = pd.DataFrame(
        {"SchoolAuthorityCategory": ["Public", None, "*Footnote typed into the sheet."],
         key_column: ["1001", None, None], "Total": ["10", None, None]}
    )  # fmt: skip
    rows.to_excel(path, index=False)
    return path


def test_tidy_keeps_values_and_records_the_footnote(tmp_path):
    path = _enrolment_xlsx(tmp_path / "s.xlsx", "SchoolCode")
    df, notes = opendata._tidy_school_enrolment([path])
    assert df["SchoolCode"].tolist() == ["1001"] and df["Total"].tolist() == ["10"]
    assert notes == ["*Footnote typed into the sheet."]


def test_baby_names_skip_the_title_row(tmp_path):
    path = tmp_path / "n.xlsx"
    pd.DataFrame(
        [
            ["Ranking", "First Name", "Frequency", "Gender", "Year"],
            ["1", "Nan", "5", "Girl", "2020"],
        ],
        columns=["Title of the report", "", " ", "  ", "   "],
    ).to_excel(path, index=False)
    df, _ = opendata._tidy_baby_names([path])
    assert df["First Name"].tolist() == ["Nan"]  # a real name, not a missing value


def test_download_uses_the_portal_and_writes_provenance(tmp_path, monkeypatch):
    source = _enrolment_xlsx(tmp_path / "src.xlsx", "SchoolCode")
    monkeypatch.setattr(opendata, "_get", lambda url: source.read_bytes())
    path = opendata.download("school_enrolment", tmp_path / "raw")
    assert pd.read_csv(path, dtype=str)["SchoolCode"].tolist() == ["1001"]
    prov = json.loads((tmp_path / "raw" / "school_enrolment.provenance.json").read_text())
    assert prov["licence"] == "Open Government Licence - Alberta"
    assert prov["rows"] == 1 and len(prov["raw_files"][0]["sha256"]) == 64
    assert prov["notes_removed_from_data"] == ["*Footnote typed into the sheet."]
    assert "saved_by_hand" not in prov


def test_files_saved_by_hand_need_no_network(tmp_path, monkeypatch):
    def no_network(url):
        raise AssertionError("must not download")

    monkeypatch.setattr(opendata, "_get", no_network)
    saved = tmp_path / "saved.csv"
    saved.write_text("Program_ID_hash,Phone_Number\nabc,7805550100\n", encoding="utf-8")
    opendata.download("child_care", tmp_path / "raw", files=[str(saved)])
    prov = json.loads((tmp_path / "raw" / "child_care.provenance.json").read_text())
    assert prov["saved_by_hand"] == ["saved.csv"] and prov["rows"] == 1
    with pytest.raises(ValueError, match="published as 2 file"):
        opendata.download("baby_names", tmp_path / "raw", files=[str(saved)])
    with pytest.raises(FileNotFoundError):
        opendata.download("child_care", tmp_path / "raw", files=[str(tmp_path / "nope.csv")])
    with pytest.raises(KeyError, match="Unknown dataset 'nope'"):
        opendata.download("nope", tmp_path)


def test_get_retries_then_explains_the_fallback(monkeypatch):
    calls = []

    def fail(req, timeout):
        calls.append(req.full_url)
        raise urllib.error.URLError("500")

    monkeypatch.setattr(opendata.urllib.request, "urlopen", fail)
    monkeypatch.setattr(opendata.time, "sleep", lambda s: None)
    with pytest.raises(RuntimeError, match="pass it with --file"):
        opendata._get("https://example.org/x", retries=2)
    assert len(calls) == 3


def test_every_dataset_is_cited():
    for ds in opendata.DATASETS.values():
        assert ds.page_url.startswith("https://open.alberta.ca/opendata/")
        assert ds.attribution.startswith("Contains information licensed under")
        assert all(u.startswith("https://open.alberta.ca/dataset/") for u in ds.urls)
