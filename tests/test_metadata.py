import datetime as dt
import json
import shutil
import typing

import pytest
import yaml

from govkit import metadata, pii
from govkit.metadata import MetadataError

TODAY = dt.date(2026, 12, 22)


def _codes(v):
    return sorted({(c.code, c.severity) for c in v.checks})


def _write(tmp_path, base, name="m.yaml", **changes):
    """A copy of a demo metadata file with some keys changed (None removes a key)."""
    data = yaml.safe_load(base.read_text(encoding="utf-8"))
    for key, value in changes.items():
        if value is None:
            data.pop(key, None)
        else:
            data[key] = value
    path = tmp_path / name
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return path


@pytest.fixture
def child_care(demo_dir):
    return demo_dir / "metadata" / "child_care.yaml"


@pytest.fixture
def services(demo_dir):
    return demo_dir / "metadata" / "student_services.yaml"


def test_demo_metadata_passes(demo_dir):
    results = metadata.validate_many([demo_dir / "metadata"], today=TODAY)
    assert len(results) == 4 and all(r.ok for r in results)
    by_id = {r.metadata.id: r for r in results}
    care = by_id["child-care-programs-2026-09"]
    assert care.checks == [] and care.rows == 690
    assert care.reviewed == ["Program_Address", "Postal_Code", "Phone_Number"]
    synthetic = by_id["student-services-synthetic"]
    assert _codes(synthetic) == [("M006", "warning"), ("M007", "warning"), ("M008", "warning"),
                                 ("M016", "warning")]  # fmt: skip


def test_the_standard_matches_the_scanner():
    assert set(typing.get_args(metadata.PIType)) == set(pii.TYPES) | {"none"}


def test_messages_name_the_problem(tmp_path, child_care):
    data = yaml.safe_load(child_care.read_text(encoding="utf-8"))
    del data["roles"]["steward"]
    data["clasification"] = "public"
    data["access"] = "everyone"
    data["contact"]["email"] = "not an address"
    data["modified"] = "last week"
    data["id"] = "Child Care"
    data["fields"][7]["allowed_values"] = [True, False]
    data["contact"]["name"] = {"first": "Data", "last": "Office"}
    data["keywords"] = "child care"
    path = tmp_path / "bad.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    with pytest.raises(MetadataError) as exc:
        metadata.load(path)
    problems = dict(exc.value.problems)
    assert problems["roles.steward"] == "is required"
    assert problems["clasification"].startswith("is not part of the standard")
    assert problems["access"] == "must be one of: open, restricted or internal"
    assert problems["contact.email"] == "is not an e-mail address"
    assert problems["keywords"] == "should be a list: [a, b], or one '- item' per line"
    assert problems["contact.name"] == "should be a single piece of text"
    assert problems["modified"] == "is not a date: write it as YYYY-MM-DD"
    assert problems["id"].startswith("must be lower-case letters")
    # The location names the field, not only its position in the list.
    assert "quote values such as 'TRUE'" in problems["fields[7].allowed_values (Day_Care)"]
    v = metadata.validate(path, today=TODAY)
    assert {c.code for c in v.checks} == {"M001"} and not v.ok


def test_unreadable_files(tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("id: [unclosed", encoding="utf-8")
    with pytest.raises(MetadataError, match="is not valid YAML"):
        metadata.load(bad)
    bad.write_text("- a list\n", encoding="utf-8")
    with pytest.raises(MetadataError, match="should hold a mapping"):
        metadata.load(bad)
    with pytest.raises(MetadataError, match="file not found"):
        metadata.load(tmp_path / "missing.yaml")


def test_columns_and_values_against_the_data(tmp_path, child_care, demo_dir):
    data = yaml.safe_load(child_care.read_text(encoding="utf-8"))
    data["distribution"]["path"] = str(demo_dir / "data" / "sample" / "child_care.csv")
    fields = {f["name"]: f for f in data["fields"]}
    del fields["Program_City"]
    fields["Shoe_Size"] = {"name": "Shoe_Size", "description": "Not in the data."}
    fields["Capacity"]["missing_values"] = []  # "null" now breaks the integer type
    fields["Type_of_Program"]["allowed_values"] = ["Facility Based"]
    fields["Remedy_Date"]["required"] = True
    fields["Program_ID_hash"]["unique"] = True
    data["fields"] = list(fields.values())
    path = tmp_path / "m.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    v = metadata.validate(path, today=TODAY)
    found = {(c.code, c.where): c.message for c in v.checks}
    assert ("M003", "fields.Program_City") in found
    assert ("M004", "fields.Shoe_Size") in found
    assert found[("M005", "fields.Capacity")].endswith("are not integers, e.g. 'null'")
    assert (
        "not among the allowed values, e.g. 'Home Based'"
        in found[("M006", "fields.Type_of_Program")]
    )
    assert "rows have no value" in found[("M007", "fields.Remedy_Date")]
    assert "appear more than once" in found[("M008", "fields.Program_ID_hash")]
    assert {c.severity for c in v.checks if c.code in ("M005", "M006", "M007", "M008")} == {
        "warning"
    }


def test_personal_information_must_be_declared(tmp_path, services):
    data = yaml.safe_load(services.read_text(encoding="utf-8"))
    data["distribution"]["path"] = str((services.parent / data["distribution"]["path"]).resolve())
    for f in data["fields"]:
        if f["name"] in ("guardian_phone", "case_notes"):
            f.pop("personal_information")
    data["contains_personal_information"] = False
    data["classification"] = "public"
    path = tmp_path / "m.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    v = metadata.validate(path, today=TODAY)
    found = {(c.code, c.where): c for c in v.checks}
    assert found[("M009", "fields.guardian_phone")].severity == "error"
    assert "mark it with personal_information: PHONE" in found[("M009", "fields.guardian_phone")
                                                               ].message  # fmt: skip
    text = found[("M010", "fields.case_notes")]
    assert text.severity == "warning" and "PERSON_NAME" in text.message
    assert ("M011", "contains_personal_information") in found
    assert ("M015", "classification") in found


def test_privacy_records_are_required(tmp_path, services):
    data = yaml.safe_load(services.read_text(encoding="utf-8"))
    data.pop("personal_information")
    data["distribution"] = {"download_url": "https://example.org/data.csv"}
    data["fields"][2].pop("purpose")
    data["access"] = "open"
    path = tmp_path / "m.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    codes = {c.code for c in metadata.validate(path, today=TODAY).checks}
    assert {"M002", "M013", "M014", "M015", "M017"} <= codes


def test_open_data_that_holds_none(tmp_path, child_care):
    v = metadata.validate(_write(tmp_path, child_care, contains_personal_information=True,
                                 classification="protected-a", access="internal",
                                 personal_information={"purpose": "x", "legal_authority": "y",
                                                       "pia": {"status": "completed"}}),
                          today=TODAY)  # fmt: skip
    # The copy sits elsewhere, so its data is not found; the declared checks still run.
    assert ("M002", "error") in _codes(v)


def test_dates(tmp_path, child_care):
    stale = metadata.validate(_write(tmp_path, child_care, modified="2026-03-01"), today=TODAY)
    assert [c.message for c in stale.checks if c.code == "M018"] == [
        "last modified 2026-03-01 (296 days ago), but updated quarterly"
    ]
    v = metadata.validate(_write(tmp_path, child_care, issued="2027-01-01", modified="2027-01-02",
                                 temporal_coverage={"start": "2026-09-30", "end": "2025-04-01"}),
                          today=TODAY)  # fmt: skip
    m019 = [c.message for c in v.checks if c.code == "M019"]
    assert "issued (2027-01-01) is in the future" in m019
    assert "temporal_coverage starts after it ends" in m019
    v = metadata.validate(_write(tmp_path, child_care, issued="2026-12-01"), today=TODAY)
    assert "issued (2026-12-01) is after modified (2026-11-03)" in [c.message for c in v.checks]


def test_duplicate_ids(tmp_path, child_care):
    for name in ("a.yaml", "b.yaml"):
        shutil.copy(child_care, tmp_path / name)
    results = metadata.validate_many([tmp_path], today=TODAY)
    assert [c.message for r in results for c in r.checks if c.code == "M020"] == [
        "the id 'child-care-programs-2026-09' is also used by b.yaml",
        "the id 'child-care-programs-2026-09' is also used by a.yaml",
    ]


def test_reports(tmp_path, demo_dir):
    results = metadata.validate_many([demo_dir / "metadata"], today=TODAY)
    j, m = metadata.write_report(results, tmp_path)
    data = json.loads(j.read_text())
    assert [r["ok"] for r in data] == [True] * 4
    text = m.read_text(encoding="utf-8")
    row = "| student_services.yaml | Student support services records (synthetic) | pass | 0 | 4 |"
    assert row in text
    assert "Reviewed and marked as not personal information: `SchoolName`." in text
    assert "SSR-" in text  # record numbers are not personal; masked fields would be


def test_json_schema_and_dcat(demo_dir):
    schema = metadata.json_schema()
    assert "classification" in schema["properties"] and "roles" in schema["required"]
    md = metadata.load(demo_dir / "metadata" / "child_care.yaml")
    entry = metadata.to_dcat(md)
    assert entry["@type"] == "dcat:Dataset" and entry["dct:identifier"] == md.id
    assert entry["dct:accrualPeriodicity"] == {"@id": "http://purl.org/cld/freq/quarterly"}
    assert entry["dct:license"] == {"@id": "https://open.alberta.ca/licence"}
    assert entry["dct:temporal"]["dcat:startDate"]["@value"] == "2025-04-01"
    assert entry["dcat:distribution"][0]["dcat:downloadURL"]["@id"].endswith("202609.csv")
    cat = metadata.dcat_catalogue([md], "Demo", base_url="https://example.org/data")
    assert cat["@context"]["dcat"] == "http://www.w3.org/ns/dcat#"
    services = metadata.load(demo_dir / "metadata" / "student_services.yaml")
    dist = metadata.to_dcat(services, base_url="https://example.org/data")["dcat:distribution"][0]
    assert dist["dcat:accessURL"]["@id"] == "https://example.org/data/student_services.csv"
    assert "dct:license" not in metadata.to_dcat(services)
