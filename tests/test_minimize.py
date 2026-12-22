from govkit import metadata, minimize
from govkit.io import read_table
from tests.conftest import SAMPLE


def test_review_of_the_synthetic_records(demo_dir, synthetic, tmp_path):
    df, _ = synthetic
    md = metadata.load(demo_dir / "metadata" / "student_services.yaml")
    m = minimize.review(df, md)
    held = [f.field for f in m.fields if f.personal_information]
    assert len(held) == 14 and len(m.fields) == 25
    assert m.without_purpose == []
    assert {"guardian_name", "guardian_phone", "guardian_email"} <= set(
        m.shared_purposes[0]["fields"]
    )
    # Date of birth, gender and postal code single out every synthetic student.
    assert m.quasi_identifiers == ["date_of_birth", "gender", "postal_code"]
    assert m.unique_on_quasi == 1.0
    assert m.text_findings["case_notes"]["PERSON_NAME"] > 0
    paths = minimize.write(m, tmp_path)
    text = paths[1].read_text(encoding="utf-8")
    assert "guardian_email" in text and "single out" in text


def test_review_without_metadata_asks_for_purposes(synthetic):
    df, _ = synthetic
    m = minimize.review(df[["first_name", "guardian_phone", "grade"]], label="no-metadata")
    assert [f.field for f in m.without_purpose] == ["first_name", "guardian_phone"]
    actions = {f.field: f.action for f in m.fields}
    assert "mark it in the metadata" in actions["first_name"]
    assert actions["grade"] == "keep"


def test_reviewed_fields_of_open_data_are_not_personal(demo_dir):
    md = metadata.load(demo_dir / "metadata" / "child_care.yaml")
    df = read_table(SAMPLE / "child_care.csv").frame
    m = minimize.review(df, md)
    assert not any(f.personal_information for f in m.fields)
    assert m.unique_on_quasi is None
