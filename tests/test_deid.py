import pandas as pd
import pytest

from govkit import deid, metadata, pii
from govkit.deid import DeidError


@pytest.fixture(scope="module")
def released(demo_dir, synthetic):
    df, _ = synthetic
    md = metadata.load(demo_dir / "metadata" / "student_services.yaml")
    plan = deid.load_plan(demo_dir / "deid" / "student_services.yaml")
    out, result = deid.apply(df, plan, md, base=demo_dir / "deid")
    return df, plan, out, result


def test_plan_short_forms(demo_dir):
    plan = deid.load_plan(demo_dir / "deid" / "student_services.yaml")
    dob = plan.fields["date_of_birth"]
    assert (dob.action, dob.to, dob.rename) == ("generalize", "year", "birth_year")
    assert plan.fields["record_id"].action == "drop"
    assert plan.k == 5 and plan.quasi_identifiers == ["date_of_birth", "gender", "postal_code"]


@pytest.mark.parametrize(
    "text, message",
    [
        ("fields: {a: keep}\n", "purpose: is required"),
        ("purpose: x\nfields: {a: shred}\n", "fields.a.action: must be one of"),
        ("purpose: x\nfields: {a: {generalize: decade}}\n", "generalize to one of"),
        ("purpose: x\nk: 1\nfields: {a: keep}\n", "k:"),
        ("purpose: [unclosed\n", "not valid YAML"),
    ],
)
def test_plan_errors_say_where(tmp_path, text, message):
    path = tmp_path / "plan.yaml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(DeidError) as exc:
        deid.load_plan(path)
    assert message in str(exc.value)


def test_pseudonyms_are_stable_and_keyed():
    a, b = b"k" * 32, b"j" * 32
    assert deid.pseudonym("123456", a) == deid.pseudonym("123456", a)
    assert deid.pseudonym("123456", a) != deid.pseudonym("123456", b)
    assert deid.pseudonym("123456", a) != deid.pseudonym("123457", a)
    p = deid.pseudonym("123456", a)
    assert p.startswith("P-") and len(p) == 14


def test_keys(tmp_path):
    path = deid.make_key(tmp_path / "keys" / "k.key")
    assert len(path.read_text().strip()) == 64
    with pytest.raises(DeidError, match="a new key would change every pseudonym"):
        deid.make_key(path)
    plan = deid.Plan(purpose="x", key_file="missing.key", fields={"a": "pseudonymize"})
    df = pd.DataFrame({"a": ["1", "2"]})
    with pytest.raises(DeidError, match="govkit keygen"):
        deid.apply(df, plan, base=tmp_path)
    (tmp_path / "short.key").write_text("abc")
    plan.key_file = "short.key"
    with pytest.raises(DeidError, match="too short"):
        deid.apply(df, plan, base=tmp_path)
    plan.key_file = None
    with pytest.raises(DeidError, match="needs key_file"):
        deid.apply(df, plan, base=tmp_path)


def test_generalization_hierarchies():
    dates = pd.Series(["2015-03-14", None, "not a date"])
    assert deid.generalize(dates, "date", 1).tolist()[0] == "2015-03"
    assert deid.generalize(dates, "date", 2).tolist()[0] == "2015"
    assert deid.generalize(dates, "date", 3).tolist()[0] == "2015-2019"
    assert deid.generalize(dates, "date", 4).tolist()[0] == "2010-2019"
    five = deid.generalize(dates, "date", 3)
    assert pd.isna(five[1]) and five[2] == "*"
    assert deid.generalize(dates, "date", 5).tolist()[0] == "*"
    postal = pd.Series(["t5k 2j1", "T2P1J9", None])
    assert deid.generalize(postal, "postal", 1).tolist()[:2] == ["T5K", "T2P"]
    assert deid.generalize(postal, "postal", 2).tolist()[:2] == ["T5", "T2"]
    assert deid.generalize(postal, "postal", 3).tolist()[:2] == ["T", "T"]
    numbers = pd.Series([7, 12, None])
    assert deid.generalize(numbers, "number", 1).tolist()[:2] == ["5-9", "10-14"]
    assert deid.generalize(numbers, "number", 3).tolist()[:2] == ["0-19", "0-19"]
    assert deid.generalize(pd.Series(["F", "M"]), "other", 1).tolist() == ["*", "*"]
    assert deid.generalize(postal, "postal", 0) is postal


def test_redaction_replaces_what_the_scanner_finds():
    text = "Left a message for Mrs. Hall at 780-555-0199 about the bus."
    assert deid.redact(text) == "Left a message for [PERSON_NAME] at [PHONE] about the bus."
    assert deid.redact("Attended 3 of 4 sessions.") == "Attended 3 of 4 sessions."


def test_release_meets_k(released):
    df, plan, out, r = released
    k = r.kanon
    assert k.achieved and k.smallest_class >= plan.k
    assert k.suppressed_share <= plan.max_suppression
    assert r.rows_out == len(out) == len(df) - k.suppressed_rows
    # Check k from the output itself, not from the report.
    sizes = out.groupby(["birth_year", "gender", "postal_area"], dropna=False).size()
    assert sizes.min() >= plan.k and sizes.sum() == len(out)
    assert r.diversity[0].field == "support_category"


def test_release_holds_no_direct_identifiers(released):
    df, plan, out, r = released
    dropped = [f for f, fp in plan.fields.items() if fp.action == "drop"]
    assert not set(dropped) & set(out.columns)
    assert out["student_id"].str.match(r"^P-[0-9a-f]{12}$").all()
    assert not set(out["student_id"]) & set(df["student_id"].astype(str))
    assert r.rescan["direct_identifier_columns"] == []
    assert r.rescan["pseudonymized_columns"] == ["student_id"]
    # The case notes are rescanned after redaction: nothing is left in them.
    assert r.rescan["items_in_text"] == {}
    assert out["case_notes"].str.contains(r"\[PERSON_NAME\]").any()
    assert out["referral_date"].dropna().str.match(r"^\d{4}-\d{2}$").all()
    assert out["birth_year"].str.match(r"^\d{4}(-\d{4})?$").all()


def test_reports(released, tmp_path):
    *_, out, r = released
    paths = deid.write(out, r, tmp_path)
    assert [p.name for p in paths] == [
        "student-services-synthetic.deidentified.csv",
        "student-services-synthetic.deidentification.json",
        "student-services-synthetic.deidentification.md",
    ]
    text = paths[2].read_text(encoding="utf-8")
    assert "## k-anonymity (k = 5): met" in text and "k counts records, not people" in text
    assert len(deid.write(out, r, tmp_path / "x", include_data=False)) == 2


def test_plan_must_cover_every_field():
    df = pd.DataFrame({"a": [1, 2], "b": [3, 4]})
    with pytest.raises(DeidError, match="says nothing about: b"):
        deid.apply(df, deid.Plan(purpose="x", fields={"a": "keep"}))
    out, _ = deid.apply(df, deid.Plan(purpose="x", default="drop", fields={"a": "keep"}))
    assert list(out.columns) == ["a"]
    with pytest.raises(DeidError, match="not in the data: c"):
        deid.apply(df, deid.Plan(purpose="x", default="drop", fields={"c": "keep"}))


def test_quasi_identifiers_must_be_kept_or_generalized():
    df = pd.DataFrame({"a": [1, 2], "b": [3, 4]})
    plan = deid.Plan(purpose="x", quasi_identifiers=["a"], fields={"a": "drop", "b": "keep"})
    with pytest.raises(DeidError, match="must keep or generalize it, not drop"):
        deid.apply(df, plan)
    plan = deid.Plan(purpose="x", quasi_identifiers=["z"], fields={"a": "keep", "b": "keep"})
    with pytest.raises(DeidError, match="z is listed"):
        deid.apply(df, plan)
    plan = deid.Plan(purpose="x", fields={"a": {"generalize": "year"}, "b": "keep"})
    with pytest.raises(DeidError, match="does not hold dates"):
        deid.apply(pd.DataFrame({"a": ["x", "y"], "b": [1, 2]}), plan)


def test_k_cannot_be_met_on_too_few_rows():
    df = pd.DataFrame({"age": [30, 41, 52], "sex": ["F", "M", "F"]})
    plan = deid.Plan(purpose="x", quasi_identifiers=["age", "sex"], k=5, max_suppression=0,
                     fields={"age": "keep", "sex": "keep"})  # fmt: skip
    out, r = deid.apply(df, plan)
    assert not r.kanon.achieved and r.kanon.suppressed_rows == 0 and len(out) == 3
    assert "NOT met" in deid.markdown(r)


def test_search_generalizes_the_field_with_most_values():
    # Every (age, sex) pair is unique; age has more values, so it is generalized first.
    df = pd.DataFrame({"age": list(range(30, 40)) * 2, "sex": ["F"] * 10 + ["M"] * 10})
    plan = deid.Plan(purpose="x", quasi_identifiers=["age", "sex"], k=2, max_suppression=0,
                     fields={"age": "keep", "sex": "keep"})  # fmt: skip
    out, r = deid.apply(df, plan)
    assert r.kanon.achieved and r.kanon.steps == ["age to band of 5"]
    assert sorted(out["age"].unique()) == ["30-34", "35-39"]


def test_mask_keeps_the_shape():
    df = pd.DataFrame({"phone": ["780-555-0199", None]})
    out, _ = deid.apply(df, deid.Plan(purpose="x", fields={"phone": "mask"}))
    assert out["phone"][0] == pii.mask("780-555-0199", "PHONE") and pd.isna(out["phone"][1])


def test_a_key_held_in_memory_replaces_the_key_file(tmp_path):
    plan = deid.Plan(purpose="x", key_file="nowhere.key", fields={"a": "pseudonymize"})
    out, r = deid.apply(pd.DataFrame({"a": ["1"]}), plan, base=tmp_path, key=b"m" * 32)
    assert out["a"][0] == deid.pseudonym("1", b"m" * 32)
    assert any("keep the key file with the data custodian" in n for n in r.notes)
