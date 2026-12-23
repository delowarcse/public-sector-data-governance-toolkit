"""A static HTML data catalogue built from metadata files and the checks run on them.

The catalogue is a folder of plain HTML pages that open from a shared drive
as well as from a web server, with nothing loaded from elsewhere: an index
of datasets with a search box, and one page per dataset with its governance
facts, data dictionary, quality scores and metadata checks. Beside the pages
sits catalogue.jsonld, the same catalogue in DCAT (the W3C vocabulary open
data portals use), so other catalogues can harvest it.

Example values appear only for public datasets, and never for fields that
hold personal information.
"""

from __future__ import annotations

import datetime as dt
import json
import shutil
from dataclasses import dataclass, replace
from pathlib import Path

import pandas as pd
from jinja2 import Environment, FileSystemLoader

from govkit import __version__, dictionary
from govkit.deid import DeidResult
from govkit.dictionary import Dictionary
from govkit.metadata import DatasetMetadata, Validation, dcat_catalogue, to_dcat
from govkit.minimize import Minimization
from govkit.quality import QualityReport

WEB = Path(__file__).parent / "web"
LABELS = {"public": "Public", "protected-a": "Protected A", "protected-b": "Protected B",
          "protected-c": "Protected C"}  # fmt: skip


UPDATED = {"daily": "updated daily", "weekly": "updated weekly", "monthly": "updated monthly",
           "quarterly": "updated quarterly", "semiannual": "updated twice a year",
           "annual": "updated yearly", "irregular": "updated irregularly",
           "continuous": "updated continuously", "one-time": "published once"}  # fmt: skip


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


@dataclass
class Record:
    """One dataset and whatever was found out about it."""

    md: DatasetMetadata
    validation: Validation | None = None
    dictionary: Dictionary | None = None
    quality: QualityReport | None = None
    minimization: Minimization | None = None
    deid: DeidResult | None = None

    @property
    def rows(self) -> int | None:
        for found in (self.dictionary, self.quality, self.validation):
            if found is not None and getattr(found, "rows", None) is not None:
                return found.rows
        return None

    @property
    def status_class(self) -> str:
        v = self.validation
        if v is None:
            return "warn"
        return "fail" if v.errors else "warn" if v.warnings else "pass"

    @property
    def status_text(self) -> str:
        v = self.validation
        if v is None:
            return "not checked"
        if v.errors:
            return _plural(len(v.errors), "error")
        return _plural(len(v.warnings), "warning") if v.warnings else "pass"

    @property
    def search_text(self) -> str:
        md = self.md
        return " ".join([md.id, md.title, md.description, md.publisher, md.theme,
                         *md.keywords]).lower()  # fmt: skip


def _json_for_script(data: dict) -> str:
    # "</" inside a script element would end it early.
    return json.dumps(data, ensure_ascii=True).replace("</", "<\\/")


def _entries(r: Record) -> list[dictionary.Entry]:
    if r.dictionary is not None:
        entries = r.dictionary.entries
    else:
        # No data to profile: describe the fields from the metadata alone.
        empty = pd.DataFrame({f.name: pd.Series(dtype=object) for f in r.md.fields})
        entries = dictionary.build(empty, r.md).entries
    if r.md.classification == "public":
        return entries
    # A range or a count of personal values (the oldest birth date, say) can point to one
    # person, so pages for data that is not public show only what the metadata allows.
    shown = []
    for e in entries:
        if e.personal_information not in ("", "none"):
            spec = r.md.field(e.field)
            allowed = spec.allowed_values if spec else None
            e = replace(e, values="one of: " + ", ".join(allowed) if allowed
                        else "not shown: personal information")  # fmt: skip
        shown.append(e)
    return shown


def build(
    records: list[Record],
    out_dir: str | Path,
    title: str = "Data catalogue",
    description: str = "",
    base_url: str = "",
    generated: dt.date | None = None,
) -> list[Path]:
    """Write the catalogue: index.html, one page per dataset, the stylesheet and DCAT."""
    out = Path(out_dir)
    (out / "datasets").mkdir(parents=True, exist_ok=True)
    records = sorted(records, key=lambda r: r.md.title.lower())
    generated = generated or dt.date.today()
    env = Environment(loader=FileSystemLoader(WEB), autoescape=True)
    common = {"title": title, "labels": LABELS, "updated": UPDATED, "generated": generated,
              "version": __version__}  # fmt: skip

    catalogue = dcat_catalogue([r.md for r in records], title, base_url)
    totals = {
        "fields": sum(len(r.md.fields) for r in records),
        "rules": sum(len(r.quality.rules) for r in records if r.quality),
        "passing": sum(1 for r in records if r.validation is not None and r.validation.ok),
    }
    index = env.get_template("index.html.j2").render(
        **common, description=description, records=records, totals=totals,
        classifications=[c for c in LABELS if any(r.md.classification == c for r in records)],
        themes=sorted({r.md.theme for r in records}), jsonld=_json_for_script(catalogue),
    )  # fmt: skip
    paths = [out / "index.html"]
    paths[0].write_text(index, encoding="utf-8", newline="\n")

    page = env.get_template("dataset.html.j2")
    for r in records:
        jsonld = {"@context": catalogue["@context"], **to_dcat(r.md, base_url)}
        html = page.render(
            **common, r=r, md=r.md, v=r.validation, q=r.quality, m=r.minimization, d=r.deid,
            entries=_entries(r), show_examples=r.md.classification == "public",
            jsonld=_json_for_script(jsonld),
        )  # fmt: skip
        path = out / "datasets" / f"{r.md.id}.html"
        path.write_text(html, encoding="utf-8", newline="\n")
        paths.append(path)

    shutil.copyfile(WEB / "catalogue.css", out / "catalogue.css")
    dcat = out / "catalogue.jsonld"
    dcat.write_text(json.dumps(catalogue, indent=2) + "\n", encoding="utf-8", newline="\n")
    return paths + [out / "catalogue.css", dcat]
