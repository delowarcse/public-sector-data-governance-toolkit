"""govkit run: every check for every dataset a config file lists, then the catalogue.

A run reads a small YAML file (govkit.yaml) that says where the metadata
files are and where the reports go. For each dataset it validates the
metadata against the data, builds the data dictionary, runs the quality
rules and scans for personal information. For datasets that hold personal
information it also reviews minimization, applies the de-identification
plan if one is named, and drafts a privacy impact assessment. Last it builds
the catalogue and a summary, and checks the gates the config sets, so a CI
job can fail when metadata has errors or quality falls below a bar.
"""

from __future__ import annotations

import datetime as dt
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, get_args

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from govkit import catalogue, deid, dictionary, metadata, minimize, pia, pii, quality
from govkit.catalogue import Record
from govkit.io import DataError, read_table
from govkit.metadata import _friendly, _where

Step = Literal["validate", "dictionary", "quality", "pii", "minimize", "deidentify", "pia",
               "catalogue"]  # fmt: skip
STEPS = list(get_args(Step))


class ConfigError(ValueError):
    pass


class Gates(BaseModel):
    """When a run counts as failed (exit status 1)."""

    model_config = ConfigDict(extra="forbid")
    metadata: Literal["errors", "warnings", "never"] = "errors"
    quality_under: float | None = Field(None, ge=0, le=100)
    k_anonymity: bool = True


class RunConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = "Data catalogue"
    description: str = ""
    metadata: list[str] = Field(default_factory=lambda: ["metadata"])
    out: str = "outputs"
    today: dt.date | None = None
    data_paths: dict[str, str] = Field(default_factory=dict)
    steps: list[Step] = Field(default_factory=lambda: list(STEPS))
    base_url: str = ""
    fail_on: Gates = Field(default_factory=Gates)

    @field_validator("metadata", mode="before")
    @classmethod
    def _one_or_many(cls, v):
        return [v] if isinstance(v, str) else v


def load_config(path: str | Path) -> RunConfig:
    path = Path(path)
    if not path.exists():
        raise ConfigError(f"{path}: file not found. Create one with `govkit init`, or pass "
                          "--config")  # fmt: skip
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise ConfigError(f"{path} is not valid YAML: {exc}") from None
    try:
        return RunConfig.model_validate(raw)
    except ValidationError as exc:
        lines = [f"  {_where(e['loc'])}: {_friendly(e)}" for e in exc.errors()]
        raise ConfigError(f"{path} is not a govkit run file:\n" + "\n".join(lines)) from None


@dataclass
class RunResult:
    config: RunConfig
    out: Path
    today: dt.date
    validations: list[metadata.Validation]
    records: list[Record]
    failures: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    files: list[Path] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.failures


def _holds_personal(md: metadata.DatasetMetadata, v: metadata.Validation) -> bool:
    found = v.scan.worst() if v.scan is not None else None
    return md.contains_personal_information or found is not None


def run(
    config_path: str | Path,
    out: str | Path | None = None,
    today: dt.date | None = None,
    config: RunConfig | None = None,
) -> RunResult:
    """Run the steps the config lists. Paths in it are relative to the config file."""
    config_path = Path(config_path)
    cfg = config or load_config(config_path)
    base = config_path.parent
    out = Path(os.path.normpath(out if out else base / cfg.out))
    today = today or cfg.today or dt.date.today()
    steps = set(cfg.steps)
    data_paths = {k: base / v for k, v in cfg.data_paths.items()}

    missing = [m for m in cfg.metadata if not (base / m).exists()]
    if missing:
        raise ConfigError("metadata not found (paths are relative to the run file): "
                          + ", ".join(missing))  # fmt: skip
    files = metadata.find_files([base / m for m in cfg.metadata])
    if not files:
        raise ConfigError("no metadata files found in: " + ", ".join(cfg.metadata))
    validations = metadata.validate_many(files, today, data_paths)
    result = RunResult(cfg, out, today, validations, [])
    if "validate" in steps:
        result.files += metadata.write_report(validations, out / "metadata")

    for v in validations:
        md = v.metadata
        if md is None:
            continue
        rec = Record(md, v)
        result.records.append(rec)
        md_path = Path(v.path)
        try:
            source = quality.data_path(md_path, md, data_paths)
            table = read_table(source, sheet=md.distribution.sheet, table=md.distribution.table)
        except (DataError, quality.RulesError) as exc:
            result.notes.append(f"{md.id}: the data could not be read, so only the metadata "
                                f"was checked ({exc})")  # fmt: skip
            continue
        df = table.frame
        if "dictionary" in steps:
            rec.dictionary = dictionary.build(df, md)
            result.files += dictionary.write(rec.dictionary, out / "dictionary", md.id)
        if "quality" in steps:
            try:
                rec.quality = quality.run_for_metadata(md_path, data_paths=data_paths, frame=df)
                result.files += quality.write_report(rec.quality, out / "quality")
            except quality.RulesError as exc:
                result.failures.append(f"{md.id}: the quality rules could not be read: {exc}")
        if "pii" in steps and v.scan is not None:
            result.files += pii.write_report(v.scan, out / "pii")
        if not _holds_personal(md, v):
            continue
        if "minimize" in steps or "pia" in steps:
            rec.minimization = minimize.review(df, md)
            if "minimize" in steps:
                result.files += minimize.write(rec.minimization, out / "privacy")
        skipped = []
        if "deidentify" in steps and md.deidentification:
            plan_path = md_path.parent / md.deidentification
            try:
                plan = deid.load_plan(plan_path)
                released, rec.deid = deid.apply(df, plan, md, base=plan_path.parent)
                achieved = rec.deid.kanon is None or rec.deid.kanon.achieved
                result.files += deid.write(released, rec.deid, out / "deidentified",
                                           include_data=achieved)  # fmt: skip
                if not achieved and cfg.fail_on.k_anonymity:
                    result.failures.append(
                        f"{md.id}: the de-identified release does not meet k = {plan.k}, so no "
                        "data file was written"
                    )
            except deid.DeidError as exc:
                skipped.append(f"The de-identification plan could not be applied: {exc}")
                result.failures.append(f"{md.id}: the de-identification plan could not be "
                                       f"applied: {exc}")  # fmt: skip
        if "pia" in steps:
            inputs = pia.Inputs(md, rec.minimization, rec.quality, rec.deid, skipped)
            result.files.append(pia.write(inputs, out / "pia", today))

    if "catalogue" in steps:
        result.files += catalogue.build(result.records, out / "catalogue", cfg.title,
                                        cfg.description, cfg.base_url, today)  # fmt: skip
    _gates(result)
    result.files += write_summary(result)
    return result


def _gates(r: RunResult) -> None:
    g = r.config.fail_on
    if g.metadata != "never":
        for v in r.validations:
            bad = v.errors + (v.warnings if g.metadata == "warnings" else [])
            if bad:
                kinds = "errors or warnings" if g.metadata == "warnings" else "errors"
                r.failures.append(f"{Path(v.path).name}: {len(bad)} metadata {kinds}")
    if g.quality_under is not None:
        for rec in r.records:
            q = rec.quality
            if q is not None and q.score is not None and q.score < g.quality_under:
                r.failures.append(f"{rec.md.id}: quality score {q.score} is under "
                                  f"{g.quality_under}")  # fmt: skip


def _privacy_cell(rec: Record) -> str:
    if rec.minimization is None:
        return "none found"
    held = sum(1 for f in rec.minimization.fields if f.personal_information)
    return f"{held} fields"


def _release_cell(rec: Record) -> str:
    k = rec.deid.kanon if rec.deid else None
    if k is None:
        return "-"
    return (f"k = {k.k} {'met' if k.achieved else 'NOT met'}, "
            f"{k.suppressed_rows:,} suppressed")  # fmt: skip


def summary_markdown(r: RunResult) -> str:
    lines = [f"# govkit run: {r.config.title}", "",
             f"As of {r.today}. {catalogue._plural(len(r.validations), 'metadata file')}, "
             f"{catalogue._plural(len(r.records), 'dataset')}.",
             "", "| Dataset | Classification | Rows | Metadata | Quality | Personal information "
             "| De-identified release |", "|---|---|---|---|---|---|---|"]  # fmt: skip
    for rec in r.records:
        q = rec.quality.score if rec.quality and rec.quality.score is not None else "-"
        rows = f"{rec.rows:,}" if rec.rows is not None else "-"
        lines.append(f"| {rec.md.id} | {rec.md.classification} | {rows} | {rec.status_text} "
                     f"| {q} | {_privacy_cell(rec)} | {_release_cell(rec)} |")  # fmt: skip
    for v in r.validations:
        if v.metadata is None:
            lines.append(f"| {Path(v.path).name} | - | - | could not be read | - | - | - |")
    lines += ["", "## Result", ""]
    lines += [f"- FAIL: {f}" for f in r.failures] or ["- PASS: every gate passed."]
    if r.notes:
        lines += ["", "## Notes", ""] + [f"- {n}" for n in r.notes]
    folders = sorted({p.parent.relative_to(r.out).parts[0] for p in r.files
                      if p.is_relative_to(r.out) and p.parent != r.out})  # fmt: skip
    lines += ["", f"Reports are in {r.out}: " + ", ".join(f"{f}/" for f in folders) + "."]
    if "catalogue" in r.config.steps:
        lines.append(f"Open {r.out / 'catalogue' / 'index.html'} to browse the catalogue.")
    return "\n".join(lines) + "\n"


def summary_dict(r: RunResult) -> dict:
    return {
        "title": r.config.title,
        "as_of": r.today.isoformat(),
        "ok": r.ok,
        "failures": r.failures,
        "notes": r.notes,
        "datasets": [
            {
                "id": rec.md.id,
                "classification": rec.md.classification,
                "rows": rec.rows,
                "metadata_errors": len(rec.validation.errors) if rec.validation else None,
                "metadata_warnings": len(rec.validation.warnings) if rec.validation else None,
                "quality_score": rec.quality.score if rec.quality else None,
                "quality_rules": len(rec.quality.rules) if rec.quality else 0,
                "personal_information_fields": sum(
                    1 for f in rec.minimization.fields if f.personal_information
                ) if rec.minimization else 0,
                "k_anonymity_met": rec.deid.kanon.achieved if rec.deid and rec.deid.kanon
                else None,
            }
            for rec in r.records
        ],
    }  # fmt: skip


def write_summary(r: RunResult) -> list[Path]:
    r.out.mkdir(parents=True, exist_ok=True)
    md = r.out / "summary.md"
    md.write_text(summary_markdown(r), encoding="utf-8", newline="\n")
    j = r.out / "summary.json"
    j.write_text(json.dumps(summary_dict(r), indent=2) + "\n", encoding="utf-8", newline="\n")
    return [md, j]
