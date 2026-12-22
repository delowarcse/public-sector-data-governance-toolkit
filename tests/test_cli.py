import json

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
