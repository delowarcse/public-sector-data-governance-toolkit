import json

import pytest

from govkit import __version__
from govkit.cli import main
from tests.conftest import SAMPLE


def test_version(capsys):
    try:
        main(["--version"])
    except SystemExit as exc:
        assert exc.code == 0
    assert capsys.readouterr().out.strip() == f"govkit {__version__}"


def test_synth_then_scan_against_truth(tmp_path, capsys):
    assert main(["synth", "--out", str(tmp_path), "--rows", "200"]) == 0
    truth = tmp_path / "student_services_truth.json"
    args = ["pii-scan", str(tmp_path / "student_services.csv"), "--truth", str(truth),
            "--out", str(tmp_path / "pii")]  # fmt: skip
    assert main(args) == 0
    out = capsys.readouterr().out
    assert "Against the truth: 12 of 12 columns" in out and "(recall 100.0%)" in out
    report = json.loads((tmp_path / "pii" / "student_services.pii.json").read_text())
    assert report["evaluation"]["text_false_positives"] == 0
    assert main([*args, "--fail-on", "direct"]) == 1
    assert "FAIL: found direct personal information" in capsys.readouterr().err


def test_allowed_columns_pass_the_gate(tmp_path, capsys):
    care = str(SAMPLE / "child_care.csv")
    out = ["--out", str(tmp_path)]
    assert main(["pii-scan", care, *out, "--fail-on", "quasi"]) == 1
    allow = ["--allow", "Program_Address", "--allow", "Postal_Code", "--allow", "Phone_Number"]
    assert main(["pii-scan", care, *out, *allow, "--fail-on", "any"]) == 0
    assert "[allowed]" in capsys.readouterr().out


def test_errors_say_what_to_fix(tmp_path, capsys):
    assert main(["pii-scan", str(tmp_path / "missing.csv")]) == 2
    assert "file not found" in capsys.readouterr().err
    care = str(SAMPLE / "child_care.csv")
    assert main(["pii-scan", care, "--allow", "Nope", "--out", str(tmp_path)]) == 2
    assert "not in the table: Nope" in capsys.readouterr().err
    assert main(["pii-scan", care, "--truth", care, "--out", str(tmp_path)]) == 2
    assert "--truth takes the truth .json file" in capsys.readouterr().err
    assert main(["download", "--file", "x.csv"]) == 2
    assert "--file is for one dataset" in capsys.readouterr().err
    assert main(["download", "--dataset", "nope", "--out", str(tmp_path)]) == 2
    assert "Unknown dataset 'nope'" in capsys.readouterr().err


def test_validate_metadata_and_dictionary(demo_dir, tmp_path, capsys):
    out = str(tmp_path / "m")
    meta = str(demo_dir / "metadata")
    assert main(["validate-metadata", meta, "--today", "2026-12-22", "--out", out]) == 0
    assert "pass  " in capsys.readouterr().out
    assert main(["validate-metadata", meta, "--today", "2026-12-22", "--out", out,
                 "--strict"]) == 1  # fmt: skip
    assert "have errors or warnings" in capsys.readouterr().err
    (tmp_path / "empty").mkdir()
    assert main(["validate-metadata", str(tmp_path / "empty")]) == 2
    assert "no .yaml or .yml metadata files" in capsys.readouterr().err
    assert main(["validate-metadata", str(tmp_path / "missing.yaml"), "--out", out]) == 1
    assert "M001 error file not found" in capsys.readouterr().out
    assert main(["validate-metadata", meta, "--today", "22/12/2026"]) == 2
    assert "--today takes a date" in capsys.readouterr().err

    dic = str(tmp_path / "d")
    assert main(["dictionary", str(demo_dir / "metadata" / "child_care.yaml"), "--out", dic]) == 0
    assert "Data dictionary for Licensed child care" in capsys.readouterr().out
    draft = tmp_path / "drafts" / "care.yaml"
    data = str(demo_dir / "data" / "sample" / "child_care.csv")
    assert main(["dictionary", data, "--out", dic, "--draft-metadata", str(draft)]) == 0
    assert "../" in draft.read_text(encoding="utf-8")  # the data path is relative to the draft
    assert main(["dictionary", data, "--out", dic, "--draft-metadata", str(draft)]) == 2
    assert "exists" in capsys.readouterr().err
    assert main(["dictionary", data, "--metadata", str(demo_dir / "metadata" / "child_care.yaml"),
                 "--out", dic]) == 0  # fmt: skip


def test_schema(tmp_path, capsys):
    assert main(["schema"]) == 0
    assert json.loads(capsys.readouterr().out)["title"] == "govkit dataset metadata"
    out = tmp_path / "s.json"
    assert main(["schema", "--out", str(out)]) == 0 and out.exists()


def test_quality(demo_dir, tmp_path, capsys):
    meta = str(demo_dir / "metadata" / "student_services.yaml")
    out = ["--out", str(tmp_path)]
    assert main(["quality", meta, *out]) == 0
    text = capsys.readouterr().out
    assert "out of 100 from 32 rules" in text and "FAIL record_id.unique" in text
    assert main(["quality", meta, *out, "--fail-under", "99.9"]) == 1
    assert "is under 99.9" in capsys.readouterr().err
    data = str(demo_dir / "data" / "synthetic" / "student_services.csv")
    rules = str(demo_dir / "rules" / "student_services.yaml")
    assert main(["quality", data, "--rules", rules, *out]) == 0
    assert main(["quality", data, *out]) == 2
    assert "a data file needs --rules" in capsys.readouterr().err


def test_privacy_commands(demo_dir, tmp_path, capsys):
    services = str(demo_dir / "metadata" / "student_services.yaml")
    assert main(["minimize", services, "--out", str(tmp_path / "p")]) == 0
    assert "14 of 25 fields hold personal information" in capsys.readouterr().out
    assert main(["deidentify", services, "--out", str(tmp_path / "d")]) == 0
    out = capsys.readouterr().out
    assert "k-anonymity with k = 5: met" in out and "direct identifiers left: none" in out
    assert (tmp_path / "d" / "student-services-synthetic.deidentified.csv").exists()
    assert main(["pia-draft", services, "--out", str(tmp_path / "pia"),
                 "--today", "2026-12-22"]) == 0  # fmt: skip
    assert "not an assessment" in capsys.readouterr().out
    care = str(demo_dir / "metadata" / "child_care.yaml")
    assert main(["deidentify", care, "--out", str(tmp_path / "d")]) == 2
    assert "give a plan with --plan" in capsys.readouterr().err


def test_keygen_and_a_release_that_fails_k(tmp_path, capsys):
    key = tmp_path / "k.key"
    assert main(["keygen", str(key)]) == 0 and key.exists()
    assert main(["keygen", str(key)]) == 2
    assert "a new key would change every pseudonym" in capsys.readouterr().err
    data = tmp_path / "people.csv"
    data.write_text("id,age,sex\n1,30,F\n2,41,M\n3,52,F\n", encoding="utf-8")
    plan = tmp_path / "plan.yaml"
    plan.write_text("purpose: test\nkey_file: k.key\nquasi_identifiers: [age, sex]\n"
                    "max_suppression: 0\nfields: {id: pseudonymize, age: keep, sex: keep}\n",
                    encoding="utf-8")  # fmt: skip
    out = tmp_path / "out"
    assert main(["deidentify", str(data), "--plan", str(plan), "--out", str(out)]) == 1
    assert "no data file was written" in capsys.readouterr().err
    assert sorted(p.name for p in out.iterdir()) == [
        "people.deidentification.json",
        "people.deidentification.md",
    ]


def test_init_run_and_demo(tmp_path, capsys):
    project = tmp_path / "p"
    assert main(["init", str(project)]) == 0
    assert "Created a govkit project" in capsys.readouterr().out
    ignored = (project / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert {"outputs/", "keys/", "*.key"} <= set(ignored)
    assert main(["run", "--config", str(project / "govkit.yaml"), "--today", "2026-12-22"]) == 0
    assert "PASS: every gate passed." in capsys.readouterr().out
    config = project / "govkit.yaml"
    config.write_text(config.read_text() + "  quality_under: 99.9\n", encoding="utf-8")
    assert main(["run", "--config", str(config), "--today", "2026-12-22"]) == 1
    assert "1 gate(s) failed" in capsys.readouterr().err
    assert main(["run", "--config", str(tmp_path / "none.yaml")]) == 2
    assert main(["demo", "--out", str(tmp_path / "demo")]) == 0
    out = capsys.readouterr().out
    assert "student-services-synthetic | protected-b | 2,500 | 4 warnings | 99.72" in out


def test_hook_options(tmp_path, capsys):
    meta = tmp_path / "metadata"
    meta.mkdir()
    starter = SAMPLE.parents[1] / "templates" / "starter"
    (meta / "x.yaml").write_text((starter / "metadata" / "library_programs.yaml").read_text())
    (tmp_path / "rules").mkdir()
    (tmp_path / "rules" / "library_programs.yaml").write_text(
        (starter / "rules" / "library_programs.yaml").read_text()
    )
    # The data is not there: a metadata-only check still passes, and writes no report.
    assert main(["validate-metadata", str(meta), "--no-report", "--out", str(tmp_path / "r")]) == 1
    assert main(["validate-metadata", str(meta), "--metadata-only", "--no-report",
                 "--out", str(tmp_path / "r")]) == 0  # fmt: skip
    assert not (tmp_path / "r").exists()
    care = str(SAMPLE / "child_care.csv")
    enrol = str(SAMPLE / "school_enrolment.csv")
    assert main(["pii-scan", care, enrol, "--no-report", "--out", str(tmp_path / "r")]) == 0
    assert capsys.readouterr().out.count("Scanned ") == 2 and not (tmp_path / "r").exists()
    assert main(["pii-scan", care, enrol, "--truth", "x.json"]) == 2
    assert "--truth scores one table" in capsys.readouterr().err


def test_app_listens_on_this_computer_by_default(monkeypatch):
    pytest.importorskip("streamlit")
    calls = []
    monkeypatch.setattr("subprocess.call", lambda cmd: calls.append(cmd) or 0)
    assert main(["app", "--headless"]) == 0
    cmd = calls[0]
    assert cmd[cmd.index("--server.address") + 1] == "127.0.0.1"
    assert cmd[cmd.index("--server.headless") + 1] == "true"
    # Whatever folder it starts in, the app sends nothing to Streamlit.
    assert cmd[cmd.index("--browser.gatherUsageStats") + 1] == "false"
    assert main(["app", "--address", "0.0.0.0", "--port", "8600"]) == 0
    cmd = calls[1]
    assert cmd[cmd.index("--server.address") + 1] == "0.0.0.0"
    assert cmd[cmd.index("--server.port") + 1] == "8600"
