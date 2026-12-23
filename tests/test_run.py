import json
import shutil

import pytest

from govkit import project, run
from govkit.run import ConfigError, Gates, RunConfig


@pytest.fixture(scope="module")
def demo_run(demo_dir, tmp_path_factory):
    return run.run(demo_dir / "govkit.yaml", out=tmp_path_factory.mktemp("run"))


def test_demo_run_passes_every_gate(demo_run):
    r = demo_run
    assert r.ok and r.failures == []
    assert sorted(rec.md.id for rec in r.records) == [
        "authority-enrolment-2025-2026",
        "child-care-programs-2026-09",
        "school-enrolment-2025-2026",
        "student-services-synthetic",
    ]
    names = {p.relative_to(r.out).as_posix() for p in r.files}
    assert "catalogue/index.html" in names and "catalogue/catalogue.jsonld" in names
    assert "deidentified/student-services-synthetic.deidentified.csv" in names
    # Privacy reports only for the dataset that holds personal information.
    assert {n for n in names if n.startswith(("pia/", "privacy/"))} == {
        "pia/student-services-synthetic.pia-draft.md",
        "privacy/student-services-synthetic.minimization.json",
        "privacy/student-services-synthetic.minimization.md",
    }
    summary = json.loads((r.out / "summary.json").read_text(encoding="utf-8"))
    assert summary["ok"] and len(summary["datasets"]) == 4
    services = next(d for d in summary["datasets"] if d["id"] == "student-services-synthetic")
    assert services["k_anonymity_met"] and services["personal_information_fields"] == 14
    text = (r.out / "summary.md").read_text(encoding="utf-8")
    assert "PASS: every gate passed." in text and "k = 5 met, 78 suppressed" in text


def test_gates(demo_dir, tmp_path):
    strict = RunConfig(metadata=["metadata"], today="2026-12-22",
                       steps=["validate", "quality"],
                       fail_on=Gates(metadata="warnings", quality_under=99.9))  # fmt: skip
    r = run.run(demo_dir / "govkit.yaml", out=tmp_path, config=strict)
    assert not r.ok
    assert "student_services.yaml: 4 metadata errors or warnings" in r.failures
    assert "student-services-synthetic: quality score 99.72 is under 99.9" in r.failures
    assert not (tmp_path / "catalogue").exists()


def test_a_missing_key_fails_the_run_but_the_pia_is_still_drafted(demo_dir, tmp_path):
    copy = tmp_path / "demo"
    shutil.copytree(demo_dir, copy)
    (copy / "keys" / "pseudonym.key").unlink()
    r = run.run(copy / "govkit.yaml", out=tmp_path / "out")
    assert len(r.failures) == 1 and "govkit keygen" in r.failures[0]
    pia = (tmp_path / "out" / "pia" / "student-services-synthetic.pia-draft.md").read_text()
    assert "The de-identification plan could not be applied" in pia


def test_unreadable_data_is_noted(demo_dir, tmp_path):
    cfg = RunConfig(metadata=["metadata/child_care.yaml"], today="2026-12-22",
                    data_paths={"child-care-programs-2026-09": "missing.csv"})  # fmt: skip
    r = run.run(demo_dir / "govkit.yaml", out=tmp_path, config=cfg)
    assert "the data could not be read" in r.notes[0]
    assert r.failures == ["child_care.yaml: 1 metadata errors"]
    assert (tmp_path / "catalogue" / "datasets" / "child-care-programs-2026-09.html").exists()


@pytest.mark.parametrize(
    "text, message",
    [
        ("title: x\nsteps: [validate, nope]\n", "steps[1]: must be one of"),
        ("titel: x\n", "titel: is not part of the standard"),
        ("fail_on: {quality_under: 120}\n", "fail_on.quality_under"),
        ("title: [\n", "not valid YAML"),
    ],
)
def test_config_errors_say_where(tmp_path, text, message):
    path = tmp_path / "govkit.yaml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ConfigError) as exc:
        run.load_config(path)
    assert message in str(exc.value)


def test_config_must_exist_and_find_metadata(tmp_path):
    with pytest.raises(ConfigError, match="govkit init"):
        run.load_config(tmp_path / "govkit.yaml")
    (tmp_path / "govkit.yaml").write_text("metadata: nowhere\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="metadata not found .*: nowhere"):
        run.run(tmp_path / "govkit.yaml")
    (tmp_path / "nowhere").mkdir()
    with pytest.raises(ConfigError, match="no metadata files found in: nowhere"):
        run.run(tmp_path / "govkit.yaml")


def test_init_makes_a_project_that_runs(tmp_path):
    files = project.init(tmp_path / "p")
    names = {f.relative_to(tmp_path / "p").as_posix() for f in files}
    assert {"govkit.yaml", "data/library_programs.csv", "templates/metadata.yaml",
            "templates/pia-worksheet.md"} <= names  # fmt: skip
    r = run.run(tmp_path / "p" / "govkit.yaml", today=run.dt.date(2026, 12, 22))
    assert r.ok
    q = r.records[0].quality
    assert sorted(x.id for x in q.failed) == ["branch.filled", "ends-after-start"]
    with pytest.raises(ValueError, match="is not empty"):
        project.init(tmp_path / "p")


def test_bundled_folders_are_found():
    for name in ("demo", "sample", "templates"):
        assert project.bundled(name).is_dir()
