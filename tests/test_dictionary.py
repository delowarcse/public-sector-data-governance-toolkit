import pandas as pd
import yaml

from govkit import dictionary, metadata
from govkit.io import read_table
from govkit.metadata import MetadataError


def _load(demo_dir, name):
    md = metadata.load(demo_dir / "metadata" / f"{name}.yaml")
    df = read_table(demo_dir / "metadata" / md.distribution.path).frame
    return df, md


def test_descriptions_merge_with_the_profile(demo_dir):
    df, md = _load(demo_dir, "child_care")
    d = dictionary.build(df, md)
    e = {x.field: x for x in d.entries}
    assert not d.draft and d.rows == 690 and len(d.entries) == 16
    assert e["Capacity"].description.startswith("The number of children")
    assert e["Capacity"].missing == 5  # the word "null", named in the metadata
    assert e["Inspection_Date"].type == "date (excel-serial)"
    assert e["Inspection_Date"].values == "2025-04-01 to 2026-09-29"
    assert e["Program_Address"].personal_information == "none"
    text = dictionary.markdown(d)
    assert "| Program_Address | Street address of the program. |" in text
    assert "reviewed: not personal" in text and "## Notes" in text


def test_personal_information_is_masked(demo_dir):
    df, md = _load(demo_dir, "student_services")
    d = dictionary.build(df, md)
    e = {x.field: x for x in d.entries}
    first = df["guardian_email"].iloc[0]
    assert e["guardian_email"].example != first and e["guardian_email"].example.count("*") >= 3
    assert e["case_notes"].example.startswith("(not shown")
    assert e["health_number"].example.endswith(df["health_number"].iloc[0][-2:])
    text = dictionary.markdown(d)
    for column in ("first_name", "last_name", "guardian_email", "health_number", "home_address"):
        assert df[column].iloc[0] not in text
    assert "## Why each field is collected" in text
    assert "| postal_code | To plan transportation routes. |" in text


def test_a_draft_without_metadata(demo_dir, tmp_path):
    df, _ = _load(demo_dir, "student_services")
    d = dictionary.build(df, title="student_services.csv")
    e = {x.field: x for x in d.entries}
    assert d.draft
    assert e["guardian_phone"].personal_information == "PHONE"
    assert e["guardian_phone"].pi_source == "scanner"
    assert e["case_notes"].personal_information.startswith("in text: ")
    assert e["referral_date"].type == "date" and e["referral_date"].type_source == "guessed"
    assert "**Draft.**" in dictionary.markdown(d)
    path = tmp_path / "draft.yaml"
    path.write_text(dictionary.draft_metadata(d, "student_services.csv", "student-services"),
                    encoding="utf-8")  # fmt: skip
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert raw["contains_personal_information"] is True
    assert raw["fields"][1] == {"name": "student_id", "description": "", "type": "identifier",
                                "personal_information": "IDENTIFIER", "purpose": ""}  # fmt: skip
    notes = next(f for f in raw["fields"] if f["name"] == "case_notes")
    assert "personal_information" not in notes
    assert notes["note"].startswith("The scanner found personal information in this text (")
    assert "PHONE" in notes["note"]
    try:
        metadata.load(path)
    except MetadataError as exc:
        assert ("title", "is empty: fill it in") in exc.problems
    else:
        raise AssertionError("a draft with blanks must not pass")


def test_fields_described_but_missing(demo_dir, tmp_path):
    df, md = _load(demo_dir, "child_care")
    d = dictionary.build(df.drop(columns=["Preschool"]), md)
    assert [e.field for e in d.entries if not e.in_data] == ["Preschool"]
    assert "## Described but not in the data\n\n- Preschool" in dictionary.markdown(d)
    paths = dictionary.write(d, tmp_path, "care")
    assert [p.name for p in paths] == ["care.dictionary.md", "care.dictionary.csv",
                                       "care.dictionary.json"]  # fmt: skip
    assert len(pd.read_csv(paths[1])) == 16


def test_values_summaries():
    df = pd.DataFrame({"n": ["1", "5", None], "x": ["1.5", "2.25", "3"], "c": ["a", "b", "a"],
                       "t": ["free text one", "free text two", "free text three"]})  # fmt: skip
    e = {x.field: x for x in dictionary.build(df).entries}
    assert e["n"].type == "integer" and e["n"].values == "1 to 5" and e["n"].missing == 1
    assert e["x"].type == "number" and e["x"].values == "1.5 to 3"
    assert e["t"].values == "3 distinct"
