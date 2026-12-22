import json
import re

import pandas as pd

from govkit import synth


def test_same_seed_same_data(synthetic):
    df, truth = synthetic
    again, truth_again = synth.generate()
    pd.testing.assert_frame_equal(df, again)
    pd.testing.assert_frame_equal(truth, truth_again)
    other, _ = synth.generate(seed=7)
    assert not df["case_notes"].equals(other["case_notes"])


def test_truth_spans_point_at_the_planted_text(synthetic):
    df, truth = synthetic
    for t in truth.itertuples():
        assert df.loc[t.row, t.column][t.start : t.end] == t.value
        assert df.loc[t.row, "record_id"] == t.record_id
    assert set(truth["pii_type"]) == {
        "PERSON_NAME", "PHONE", "EMAIL", "POSTAL_CODE", "HEALTH_NUMBER", "SIN", "DATE_OF_BIRTH",
        "STREET_ADDRESS",
    }  # fmt: skip


def test_contact_details_are_reserved_for_fiction(synthetic):
    df, truth = synthetic
    phones = pd.concat([df["guardian_phone"], truth.loc[truth.pii_type == "PHONE", "value"]])
    assert phones.map(lambda p: re.sub(r"\D", "", p)[-7:-2] == "55501").all()
    emails = pd.concat([df["student_email"], df["guardian_email"]])
    assert emails.str.endswith(("@example.com", "@students.example.org")).all()
    sins = truth.loc[truth.pii_type == "SIN", "value"].map(lambda s: re.sub(r"\D", "", s))
    assert sins.str.startswith("0").all() and sins.map(synth._luhn_ok).all()


def test_birthdays_match_grades(synthetic):
    df, _ = synthetic
    typed_wrong = df.attrs["defects"]["birth_date_in_future"]
    ok = df.drop(index=typed_wrong)
    age = 2026 - pd.to_datetime(ok["date_of_birth"]).dt.year
    grade = ok["grade"].replace("K", "0").astype(int)
    assert ((age - grade).between(5, 7)).all()
    assert (pd.to_datetime(df.loc[typed_wrong, "date_of_birth"]).dt.year > 2050).all()


def test_planted_defects(synthetic):
    df, _ = synthetic
    d = df.attrs["defects"]
    assert {k: len(v) for k, v in d.items()} == synth.DEFECTS
    rows = [r for v in d.values() for r in v]
    assert len(rows) == len(set(rows))  # each planted row breaks one rule only
    assert df["record_id"].duplicated().sum() == len(d["record_id_repeated"])
    assert df["student_id"].is_unique
    assert df.loc[d["postal_code_missing"], "postal_code"].isna().all()
    assert (df.loc[d["postal_code_malformed"], "postal_code"].str.len() == 6).all()
    ends = df.loc[d["service_end_before_start"]]
    assert (ends["service_end"] < ends["service_start"]).all()
    assert df.loc[d["closed_without_end"], "service_end"].isna().all()
    assert df.loc[d["service_type_capitalization"], "service_type"].str.isupper().all()


def test_write_records_the_truth(tmp_path):
    paths = synth.write(tmp_path, rows=50)
    assert [p.name for p in paths] == [
        "student_services.csv", "student_services_truth.csv", "student_services_truth.json",
    ]  # fmt: skip
    meta = json.loads(paths[2].read_text())
    assert meta["rows"] == 50 and meta["pii_columns"]["guardian_phone"] == "PHONE"
    assert meta["planted_in_text"] == len(pd.read_csv(paths[1]))
    assert meta["planted_defects"] == {}  # too few rows to plant them
    full = json.loads(synth.write(tmp_path / "full")[2].read_text())
    assert full["extract_date"] == "2026-11-30"
    assert {k: len(v) for k, v in full["planted_defects"].items()} == synth.DEFECTS
