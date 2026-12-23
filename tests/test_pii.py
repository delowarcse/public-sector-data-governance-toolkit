import json

import pandas as pd
import pytest

from govkit import pii, synth
from govkit.io import read_table
from tests.conftest import SAMPLE


def types(text):
    return [(m.pii_type, m.value) for m in pii.find_in_text(text)]


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Call 780-555-0134 today", [("PHONE", "780-555-0134")]),
        ("call back at (403) 555-0199.", [("PHONE", "(403) 555-0199")]),
        (
            "+1 587 555 0101 or 587.555.0102",
            [("PHONE", "+1 587 555 0101"), ("PHONE", "587.555.0102")],
        ),
        ("cell 7805550123", [("PHONE", "7805550123")]),
        ("Sent to J.Smith@Example.com.", [("EMAIL", "J.Smith@Example.com")]),
        ("Moved to T5K 2J1 and t2n1n4", [("POSTAL_CODE", "T5K 2J1"), ("POSTAL_CODE", "t2n1n4")]),
        ("Referral needs 12345-6789", [("HEALTH_NUMBER", "12345-6789")]),
        ("PHN 123456789 on file", [("HEALTH_NUMBER", "123456789")]),
        ("SIN 046 454 286 given", [("SIN", "046 454 286")]),
        ("social insurance number 046454286", [("SIN", "046454286")]),
        (
            "DOB 2012-03-14; born March 14, 2012",
            [("DATE_OF_BIRTH", "2012-03-14"), ("DATE_OF_BIRTH", "March 14, 2012")],
        ),
        ("New address 1234 Aspen Way NW", [("STREET_ADDRESS", "1234 Aspen Way NW")]),
        ("Mrs. Nguyen called", [("PERSON_NAME", "Mrs. Nguyen")]),
        ("Met with Wei Chen about it", [("PERSON_NAME", "Wei Chen")]),
        ("Spoke with her mother, Jane, today", [("PERSON_NAME", "Jane")]),
        ("Jane Smith attended", [("PERSON_NAME", "Jane Smith")]),
        ("Left a message for Mr. Hall", [("PERSON_NAME", "Mr. Hall")]),
    ],
)
def test_finds_each_kind_in_text(text, expected):
    assert types(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        *synth.DISTRACTORS,
        "Room 204, Bus 7, form RF-2026-118, file 2026-0012",
        "Inspection on 2026-02-05 found no issues",  # a date with no cue is not a birthday
        "Phone 123456789",  # nine digits with no PHN or SIN cue
        "SIN 046 454 287",  # fails the check digit
        "Thomas Aquinas Catholic School and Ross Sheppard High School",
        "Father Lacombe School, St. Albert Roman Catholic, Alberta Health",
        "Victoria Park and Rocky View",
        "met with Learning Support Team",
        "FAIRVIEW FAMILY DAY HOMES",
        "Omar Ibn Al-Khattab Centre",  # named after a person, but an organization
    ],
)
def test_ignores_what_only_looks_personal(text):
    assert types(text) == []


@pytest.mark.parametrize(
    "header, expected",
    [
        ("guardian_phone", "PHONE"), ("Phone_Number", "PHONE"), ("studentEmail", "EMAIL"),
        ("Postal Code", "POSTAL_CODE"), ("date_of_birth", "DATE_OF_BIRTH"),
        ("DOB", "DATE_OF_BIRTH"),
        ("PHN", "HEALTH_NUMBER"), ("health_number", "HEALTH_NUMBER"), ("SIN", "SIN"),
        ("home_address", "STREET_ADDRESS"), ("email_address", "EMAIL"),
        ("first_name", "PERSON_NAME"),
        ("guardianName", "PERSON_NAME"), ("Surname", "PERSON_NAME"), ("SchoolName", None),
        ("Program_Name", None), ("gender", "GENDER"), ("student_id", "IDENTIFIER"),
        ("ASN", "IDENTIFIER"), ("record_id", None), ("diagnosis", "SENSITIVE"),
        ("health_condition", "SENSITIVE"), ("Capacity", None),
    ],
)  # fmt: skip
def test_header_types(header, expected):
    assert pii.header_type(header) == expected


def test_columns_are_classified_by_values_too():
    phones = pd.Series(["780-555-0101", "(403) 555-0102", "587.555.0103", None])
    r = pii.classify_column("contact", phones)
    assert (r.pii_type, r.evidence, r.category) == ("PHONE", "values", "direct")
    dates = pd.Series(["2026-01-05", "2026-02-07"])
    assert pii.classify_column("referral_date", dates).pii_type is None  # dates need a DOB header
    assert pii.classify_column("dob", dates).pii_type == "DATE_OF_BIRTH"
    names = pd.Series(["Jane Smith", "Omar Ali", "SMITH, Jane", "Liam Wong"])
    assert pii.classify_column("col7", names).pii_type == "PERSON_NAME"
    schools = pd.Series(["Big Valley School", "Botha School"])
    assert pii.classify_column("SchoolName", schools).pii_type is None
    empty = pii.classify_column("guardian_phone", pd.Series([None, ""]))
    assert (empty.pii_type, empty.evidence) == ("PHONE", "column name")
    odd = pii.classify_column("phone", pd.Series(["n/a", "unknown"]))
    assert (odd.pii_type, odd.evidence) == ("PHONE", "column name only")


def test_masking_hides_the_content():
    assert pii.mask("jane.smith@example.org", "EMAIL") == "j***@e***.org"
    assert pii.mask("780-555-0134", "PHONE") == "***-***-**34"
    assert pii.mask("T5K 2J1", "POSTAL_CODE") == "T5K ***"
    assert pii.mask("Jane Smith", "PERSON_NAME") == "J*** S****"


def test_finds_all_planted_personal_information(synthetic):
    """The acceptance test: every planted column and item, nothing else in the notes."""
    df, truth = synthetic
    result = pii.scan_frame(df, "student_services")
    ev = pii.evaluate(result, truth, synth.PII_COLUMNS)
    assert ev["columns_found"] == ev["columns_planted"] == 12
    assert ev["extra_columns_flagged"] == []
    assert ev["text_found"] == ev["text_planted"] == len(truth)
    assert ev["text_false_positives"] == 0
    assert result.worst() == "direct"


def test_open_data_sample_flags_contact_details_of_organizations():
    care = read_table(SAMPLE / "child_care.csv").frame
    result = pii.scan_frame(care, "child_care")
    flagged = {c.column: c.pii_type for c in result.columns if c.pii_type}
    assert flagged == {"Program_Address": "STREET_ADDRESS", "Postal_Code": "POSTAL_CODE",
                       "Phone_Number": "PHONE"}  # fmt: skip
    allowed = pii.scan_frame(care, "child_care", allow=list(flagged))
    assert allowed.flagged_cells() == 0 and allowed.worst() is None


def test_reports_never_show_raw_values(tmp_path, synthetic):
    df, truth = synthetic
    result = pii.scan_frame(df.head(300), "student_services")
    ev = pii.evaluate(result, truth[truth["row"] < 300], synth.PII_COLUMNS)
    paths = pii.write_report(result, tmp_path, ev)
    assert [p.name for p in paths] == [
        "student_services.pii.json", "student_services.pii.md",
        "student_services.pii_findings.csv",
    ]  # fmt: skip
    text = "".join(p.read_text(encoding="utf-8") for p in paths[1:])
    for value in list(df.head(300)["guardian_email"]) + list(truth[truth["row"] < 300]["value"]):
        assert value not in text
    data = json.loads(paths[0].read_text())
    assert data["summary"]["rows"] == 300 and data["evaluation"]["text_recall"] == 1.0
    assert "recall 100.0%" in paths[1].read_text(encoding="utf-8")
    # The findings file counts rows from 1, as a person reading the data would.
    rows = pd.read_csv(paths[2])["row"]
    assert rows.min() == min(f.row for f in result.findings) + 1


def test_a_table_is_scanned_once_however_often_it_is_asked_for(monkeypatch):
    calls = []
    real = pii._scan
    monkeypatch.setattr(pii, "_scan", lambda df: calls.append(1) or real(df))
    monkeypatch.setattr(pii, "_SCANS", pii.OrderedDict())
    df = pd.DataFrame({"note": ["Call Jane Doe at 780-555-0101", "No contact needed"]})
    first = pii.scan_frame(df, "a")
    again = pii.scan_frame(df.copy(), "b", allow=["note"])  # same content, another object
    assert len(calls) == 1
    assert again.findings == first.findings and again.label == "b" and again.allowed == ["note"]
    changed = df.copy()
    changed.loc[1, "note"] = "Her PHN is 12345-6789"
    assert {f.pii_type for f in pii.scan_frame(changed).findings} == {
        "PERSON_NAME", "PHONE", "HEALTH_NUMBER"
    }  # fmt: skip
    assert len(calls) == 2


def test_a_missing_value_is_not_the_text_nan():
    empty = pd.DataFrame({"a": [None, "x"]}, dtype=object)
    text = pd.DataFrame({"a": ["nan", "x"]}, dtype=object)
    assert pii._fingerprint(empty) != pii._fingerprint(text)


def test_a_name_after_another_capitalized_word_is_found():
    # The pair before the name ("Met Jane") must not hide the name ("Jane Smith").
    cases = {
        "Met Jane Smith at school": "Jane Smith",
        "Call Jane Doe at 780-555-0101": "Jane Doe",
        "Saw Mary Ann Lee today": "Mary Ann Lee",
    }
    for text, name in cases.items():
        found = [m.value for m in pii.find_in_text(text) if m.pii_type == "PERSON_NAME"]
        assert found == [name], text


def test_places_and_organizations_are_not_people():
    for text in ["Ecole La Prairie", "Lac La Biche Outreach", "Iron Ridge Junior Campus",
                 "Winnifred Hutterite Colony", "Head Start, St. Angela Site"]:  # fmt: skip
        assert not [m for m in pii.find_in_text(text) if m.pii_type == "PERSON_NAME"], text


def test_clear_cache_makes_the_next_scan_read_the_table_again(monkeypatch):
    df = pd.DataFrame({"notes": ["Call Jane Doe at 780-555-0101"]})
    calls = []
    real = pii._scan
    monkeypatch.setattr(pii, "_scan", lambda frame: calls.append(1) or real(frame))
    pii.clear_cache()
    pii.scan_frame(df)
    pii.scan_frame(df)
    pii.clear_cache()
    pii.scan_frame(df)
    assert len(calls) == 2
