import json
import shutil

import pandas as pd
import pytest
import yaml

from govkit import quality, synth
from govkit.quality import Rule, RulesError

# Each planted defect and the rule that should catch exactly its rows.
CAUGHT_BY = {
    "postal_code_missing": "postal_code.filled",
    "postal_code_malformed": "postal-code-format",
    "service_type_capitalization": "service_type.allowed",
    "birth_date_in_future": "birth-date-not-future",
    "service_end_before_start": "end-after-start",
    "closed_without_end": "closed-has-end-date",
}


@pytest.fixture(scope="module")
def services_report(demo_dir):
    return quality.run_for_metadata(demo_dir / "metadata" / "student_services.yaml")


def test_every_planted_defect_is_caught(services_report, synthetic):
    df, _ = synthetic
    planted = df.attrs["defects"]
    by_id = {r.id: r for r in services_report.rules}
    for kind, rule_id in CAUGHT_BY.items():
        assert by_id[rule_id].failing_rows == planted[kind], kind
    repeated = planted["record_id_repeated"]
    both = sorted(repeated + [r - 1 for r in repeated])  # the copy and the row it copies
    assert by_id["record_id.unique"].failing_rows == both
    others = [r for r in services_report.rules if r.id not in CAUGHT_BY.values()
              and r.id not in ("record_id.unique", "school-age")]  # fmt: skip
    assert all(r.failed == 0 for r in others), [r.id for r in others if r.failed]


def test_scores(services_report):
    q = services_report
    assert len(q.rules) == 32 and q.as_of.isoformat() == "2026-11-30"
    sources = {r.source for r in q.rules}
    assert sources == {"metadata", "rules file"}
    for d, score in q.dimensions.items():
        rules = [r for r in q.rules if r.dimension == d]
        assert score == round(100 * sum(r.score for r in rules) / len(rules), 2)
    assert q.score == round(sum(q.dimensions.values()) / len(q.dimensions), 2)
    assert 99 < q.score < 100


def test_open_data_sample_passes(demo_dir):
    for name in ("school_enrolment", "authority_enrolment", "child_care"):
        q = quality.run_for_metadata(demo_dir / "metadata" / f"{name}.yaml")
        assert not [r.id for r in q.rules if not r.passed or r.error], name


def test_totals_must_match_the_other_file(demo_dir, tmp_path):
    work = tmp_path / "demo"
    for sub in ("metadata", "rules"):
        shutil.copytree(demo_dir / sub, work / sub)
    shutil.copytree(demo_dir / "data", work / "data")
    authority = work / "data" / "sample" / "authority_enrolment.csv"
    df = pd.read_csv(authority, dtype=str)
    df.loc[0, "Grade 3"] = str(int(df.loc[0, "Grade 3"]) + 1)
    df.to_csv(authority, index=False)
    q = quality.run_for_metadata(work / "metadata" / "school_enrolment.yaml")
    r = {x.id: x for x in q.rules}["totals-match-authority-file"]
    schools = pd.read_csv(work / "data" / "sample" / "school_enrolment.csv", dtype=str)
    expected = (schools["SchoolAuthorityCode"] == df.loc[0, "School Authority Code"]).sum()
    assert not r.passed and r.failed == expected


def _run(df, **rule):
    rule.setdefault("id", "r")
    rule.setdefault("dimension", "validity")
    rule.setdefault("description", "test")
    q = quality.run(df, [Rule(**rule)], label="t")
    return q.rules[0]


def test_each_check():
    df = pd.DataFrame({
        "a": ["1", "2", "2", None, "x"],
        "b": ["2026-01-01", "2026-02-01", None, "2026-03-01", "-"],
        "c": ["2025-12-01", "2026-03-01", "2026-01-01", None, None],
        "k": ["p", "p", "q", "q", "r"], "v": ["1", "1", "2", "3", "4"],
        "s": ["closed", "open", "closed", "open", "open"],
        "x": ["1", "2", "3", "4", "5"], "y": ["1", "2", "3", "4", "5"],
        "t": ["2", "4", "6", "8", "9"],
    })  # fmt: skip
    assert _run(df, check="not_null", column="a").failing_rows == [3]
    assert _run(df, check="unique", column="a").failing_rows == [1, 2]
    assert _run(df, check="unique", columns=["k", "v"]).failing_rows == [0, 1]
    assert _run(df, check="unique", columns=["k", "x"]).failed == 0
    assert _run(df, check="allowed_values", column="a", values=["1", "2"]).failing_rows == [4]
    assert _run(df, check="pattern", column="a", pattern="[0-9]").failing_rows == [4]
    assert _run(df, check="type", column="a", type="integer").failing_rows == [4]
    r = _run(df, check="between", column="a", min=2)
    assert r.failing_rows == [0] and r.applies == 3  # "x" is for the type rule to judge
    r = _run(df, check="compare", left="c", op=">=", right="b", dimension="consistency")
    assert r.applies == 2 and r.failing_rows == [0]  # "-" is not a date, so row 4 is skipped
    r = _run(df, check="required_if", column="c", when={"column": "s", "equals": "closed"})
    assert r.applies == 2 and r.failed == 0
    assert _run(df, check="empty_if", column="c", when={"column": "s", "in": ["open"]}
                ).failing_rows == [1]  # fmt: skip
    assert _run(df, check="required_if", column="a", when={"column": "b", "filled": True}
                ).failing_rows == [3]  # fmt: skip
    assert _run(df, check="determines", key="k", column="v").failing_rows == [2, 3]
    assert _run(df, check="row_sum", columns=["x", "y"], total="t").failing_rows == [4]
    mixed = _run(df, check="compare", left="b", op="<", right="x", dimension="consistency")
    assert mixed.error.endswith("b and x are not both dates")
    assert _run(df, check="not_future", column="b").failed == 0
    fresh = _run(df, check="freshness", column="b", max_age_days=30, dimension="timeliness")
    assert fresh.applies == 1 and fresh.failing_rows == []


def test_rules_that_cannot_run_are_reported(monkeypatch):
    df = pd.DataFrame({"a": ["1"]})
    r = _run(df, check="not_null", column="nope")
    assert not r.passed and r.error == "column 'nope' is not in the data"

    real = quality.evaluate_rule

    def broken(rule, ctx):
        if rule.id == "boom":
            raise ZeroDivisionError("division by zero")
        return real(rule, ctx)

    monkeypatch.setattr(quality, "evaluate_rule", broken)
    rules = [Rule(id="boom", dimension="validity", check="not_null", column="a",
                  description="x"),
             Rule(id="fine", dimension="validity", check="not_null", column="a",
                  description="x")]  # fmt: skip
    q = quality.run(df, rules, label="t")
    by_id = {r.id: r for r in q.rules}
    assert by_id["boom"].error == "ZeroDivisionError: division by zero"
    assert by_id["fine"].passed


def test_rule_file_errors(tmp_path):
    path = tmp_path / "r.yaml"

    def write(rules, **top):
        path.write_text(yaml.safe_dump({"rules": rules, **top}), encoding="utf-8")
        return path

    base = {"id": "r1", "dimension": "validity", "description": "d"}
    with pytest.raises(RulesError, match=r"rules\[0\] \(r1\): a pattern rule needs column"):
        quality.load_rules(write([{**base, "check": "pattern", "pattern": "x"}]))
    with pytest.raises(RulesError, match="not a valid regular expression"):
        quality.load_rules(write([{**base, "check": "pattern", "column": "a", "pattern": "("}]))
    with pytest.raises(RulesError, match="must be one of"):
        quality.load_rules(write([{**base, "check": "spelling", "column": "a"}]))
    with pytest.raises(RulesError, match="is not part of the standard"):
        quality.load_rules(write([{**base, "check": "not_null", "column": "a", "colour": 1}]))
    with pytest.raises(RulesError, match="rule ids used twice: r1"):
        quality.load_rules(write([{**base, "check": "not_null", "column": "a"}] * 2))
    with pytest.raises(RulesError, match="between rule needs min or max"):
        quality.load_rules(write([{**base, "check": "between", "column": "a"}]))
    # A list item that is not a mapping gets a message, not a traceback.
    with pytest.raises(RulesError, match=r"rules\[0\]: should hold key: value lines"):
        quality.load_rules(write(["not_null on a"]))
    path.write_text("rules: [unclosed", encoding="utf-8")
    with pytest.raises(RulesError, match="not valid YAML"):
        quality.load_rules(path)
    with pytest.raises(RulesError, match="file not found"):
        quality.load_rules(tmp_path / "missing.yaml")


def test_reports(services_report, tmp_path):
    j, m, h = quality.write_report(services_report, tmp_path)
    data = json.loads(j.read_text())
    assert data["rules_total"] == 32 and data["rules_failed"] == 8
    # The report counts rows from 1, like the examples beside it; the results keep positions.
    unique = next(r for r in data["rules"] if r["id"] == "record_id.unique")
    kept = next(r for r in services_report.rules if r.id == "record_id.unique")
    assert unique["failing_rows"] == [i + 1 for i in kept.failing_rows]
    assert unique["examples"][0].startswith(f"row {kept.failing_rows[0] + 1}: ")
    text = m.read_text(encoding="utf-8")
    assert "**Overall score: " in text and "| record_id.unique | uniqueness |" in text
    assert "postal_code=T" in text and "***" in text  # postal codes are masked
    page = h.read_text(encoding="utf-8")
    assert page.startswith("<!DOCTYPE html>") and "Data quality: Student support" in page


def test_planted_defects_match_the_generator():
    assert set(CAUGHT_BY) | {"record_id_repeated"} == set(synth.DEFECTS)
