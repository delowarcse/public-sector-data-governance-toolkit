import datetime as dt
import shutil

import yaml

from govkit import pia

TODAY = dt.date(2026, 12, 22)


def test_draft_for_the_synthetic_records(demo_dir, tmp_path):
    inputs = pia.gather(demo_dir / "metadata" / "student_services.yaml")
    text = pia.markdown(inputs, TODAY)
    assert "not legal advice" in text and "Prepared 2026-12-22" in text
    assert "| health_number | an Alberta personal health number | direct |" in text
    assert "postal-code-format: 12 of 2,470 rows" in text
    assert "k-anonymity with k = 5 on birth_year, gender, postal_area: met" in text
    risks = [r.risk for r in pia.risks(inputs)]
    assert any("Free text in case_notes" in r for r in risks)
    assert any("singled out" in r for r in risks)
    assert any("Inaccurate personal information" in r for r in risks)
    assert "https://www.alberta.ca/about-the-protection-of-privacy-act" in text
    path = pia.write(inputs, tmp_path, TODAY)
    assert path.name == "student-services-synthetic.pia-draft.md"


def test_draft_for_open_data_has_nothing_to_flag(demo_dir):
    inputs = pia.gather(demo_dir / "metadata" / "child_care.yaml")
    text = pia.markdown(inputs, TODAY)
    assert "No field holds personal information" in text
    assert "No de-identification plan is recorded" in text
    assert "The checks found no privacy risks to list" in text
    assert pia.risks(inputs) == []


def test_missing_purpose_and_missing_key_show_up(demo_dir, tmp_path):
    copy = tmp_path / "demo"
    shutil.copytree(demo_dir, copy)
    (copy / "keys" / "pseudonym.key").unlink()
    path = copy / "metadata" / "student_services.yaml"
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    for f in raw["fields"]:
        if f["name"] == "guardian_email":
            del f["purpose"]
    path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")
    inputs = pia.gather(path)
    assert inputs.deid is None and "govkit keygen" in inputs.skipped[0]
    found = {r.risk: r.evidence for r in pia.risks(inputs)}
    assert found["Personal information is held without a stated purpose."] == (
        "Fields: guardian_email."
    )
    assert "**none recorded**" in pia.markdown(inputs, TODAY)
