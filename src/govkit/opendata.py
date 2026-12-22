"""Download the open datasets the demo uses, with a provenance record for each.

Each dataset is fetched from the Government of Alberta's open data portal and
saved twice: the raw file exactly as published, and a tidy CSV. Tidying only
removes rows that are not data (blank rows and footnotes typed into the
sheet), and keeps the text of those footnotes in the provenance record, so
every value in the tidy file is still exactly as the publisher wrote it. The
quality checks then report what is really in the published file.

If a download is blocked, save the file from the dataset's page by hand and
run `govkit download --dataset KEY --file PATH`.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import shutil
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from govkit.io import read_table, write_table

USER_AGENT = "public-sector-data-governance-toolkit (open data download)"
OGL_ALBERTA = "Open Government Licence - Alberta"
OGL_ALBERTA_URL = "https://open.alberta.ca/licence"


@dataclass(frozen=True)
class OpenDataset:
    key: str
    title: str
    publisher: str
    page_url: str
    urls: tuple[str, ...]
    description: str
    used_for: str
    tidy: Callable[[list[Path]], tuple[pd.DataFrame, list[str]]] = field(repr=False)
    licence: str = OGL_ALBERTA
    licence_url: str = OGL_ALBERTA_URL

    @property
    def attribution(self) -> str:
        return f"Contains information licensed under the {self.licence}."


def _drop_non_data(df: pd.DataFrame, key_column: str) -> tuple[pd.DataFrame, list[str]]:
    """Rows without a key are blank lines or notes typed into the sheet."""
    keep = df[key_column].notna()
    notes = []
    for _, row in df[~keep].iterrows():
        text = " ".join(str(v) for v in row.dropna())
        if text.strip():
            notes.append(text.strip())
    return df[keep].reset_index(drop=True), notes


def _tidy_school_enrolment(paths: list[Path]) -> tuple[pd.DataFrame, list[str]]:
    return _drop_non_data(read_table(paths[0]).frame, "SchoolCode")


def _tidy_authority_enrolment(paths: list[Path]) -> tuple[pd.DataFrame, list[str]]:
    return _drop_non_data(read_table(paths[0]).frame, "School Authority Code")


def _tidy_child_care(paths: list[Path]) -> tuple[pd.DataFrame, list[str]]:
    return read_table(paths[0]).frame, []


def _tidy_baby_names(paths: list[Path]) -> tuple[pd.DataFrame, list[str]]:
    frames = []
    for path in paths:
        # The first row of each sheet is a title; the column names are on the second.
        df = pd.read_excel(path, header=1, dtype=str, keep_default_na=False, na_values=[""])
        frames.append(df.rename(columns=lambda c: " ".join(str(c).split())))
    df = pd.concat(frames, ignore_index=True)
    return _drop_non_data(df, "First Name")


ENROLMENT_PAGE = (
    "https://open.alberta.ca/opendata/student-enrolment-by-school-authority-and-grade-level"
)
ENROLMENT_BASE = "https://open.alberta.ca/dataset/ccbcf0fb-615e-44a0-b7ec-681e2ea4e1e7/resource"
NAMES_BASE = "https://open.alberta.ca/dataset/11245675-b047-49fc-8bd1-cc2ce8314a6d/resource"

DATASETS: dict[str, OpenDataset] = {
    d.key: d
    for d in (
        OpenDataset(
            key="school_enrolment",
            title="Student enrolment by school and grade level, 2025/2026",
            publisher="Government of Alberta, Education and Childcare",
            page_url=ENROLMENT_PAGE,
            urls=(
                f"{ENROLMENT_BASE}/fccf0597-1693-4f73-9def-902963fd20d1/download/"
                "ecc-school-enrolment-data-2025-2026.xlsx",
            ),
            description="Students enrolled in each Alberta school, by grade, as reported "
            "by school authorities for the 2025/2026 school year.",
            used_for="Data dictionary, quality rules (totals, codes), PII false positives",
            tidy=_tidy_school_enrolment,
        ),
        OpenDataset(
            key="authority_enrolment",
            title="Student enrolment by school authority and grade level, 2025/2026",
            publisher="Government of Alberta, Education and Childcare",
            page_url=ENROLMENT_PAGE,
            urls=(
                f"{ENROLMENT_BASE}/b0f4a68f-9233-45a7-9105-d61492fa123b/download/"
                "ecc-authority-enrolment-data-2025-2026.xlsx",
            ),
            description="Students enrolled in each Alberta school authority, by grade, "
            "for the 2025/2026 school year.",
            used_for="Consistency between the school and authority files",
            tidy=_tidy_authority_enrolment,
        ),
        OpenDataset(
            key="child_care",
            title="Child Care Information, September 2026",
            publisher="Government of Alberta, Education and Childcare",
            page_url="https://open.alberta.ca/opendata/childcareinformation",
            urls=(
                "https://open.alberta.ca/dataset/e4ecb4fa-28b5-4abb-8c32-b2a76d2a6ee0/resource/"
                "57cb316f-95a8-4e07-8f2a-66a0f0630346/download/child-care-open-data-202609.csv",
            ),
            description="Licensed child care programs in Alberta: location, contact "
            "number, type, capacity and inspection results.",
            used_for="Data dictionary, quality rules (dates, placeholders), PII false "
            "positives on organizations' contact details",
            tidy=_tidy_child_care,
        ),
        OpenDataset(
            key="baby_names",
            title="Frequency and ranking of baby names by year and gender, 1980 to 2025",
            publisher="Government of Alberta, Service Alberta",
            page_url="https://open.alberta.ca/opendata/frequency-and-ranking-of-baby-names-by-year-and-gender",
            urls=(
                f"{NAMES_BASE}/e8aac308-c754-484c-b446-0c57ed0e8d37/download/"
                "baby-names-frequency_1980_2020.xlsx",
                f"{NAMES_BASE}/754e4f4b-7324-4a65-908b-20da73661331/download/"
                "baby-names-frequency_2025.xlsx",
            ),
            description="How many babies born in Alberta were given each first name, "
            "by year and gender.",
            used_for="The list of first names the PII scanner recognizes",
            tidy=_tidy_baby_names,
        ),
    )
}


def _get(url: str, retries: int = 4, timeout: int = 300) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except (urllib.error.URLError, TimeoutError) as exc:
            # The portal answers some requests with a 500 and the next one fine.
            if attempt == retries:
                raise RuntimeError(
                    f"Download failed after {retries + 1} attempts: {url}\n{exc}\n"
                    f"Save the file from the dataset's page by hand and pass it with --file."
                ) from exc
            time.sleep(2**attempt)
    raise AssertionError("unreachable")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def dataset(key: str) -> OpenDataset:
    if key not in DATASETS:
        raise KeyError(f"Unknown dataset '{key}'. Choose from: {', '.join(DATASETS)}")
    return DATASETS[key]


def download(
    key: str, data_dir: str | Path, refresh: bool = False, files: list[str] | None = None
) -> Path:
    """Fetch one dataset (or use files saved by hand), tidy it, and write its provenance."""
    ds = dataset(key)
    data_dir = Path(data_dir)
    raw_dir = data_dir / key
    raw_dir.mkdir(parents=True, exist_ok=True)
    raw_paths: list[Path] = []
    if files:
        if len(files) != len(ds.urls):
            raise ValueError(f"{key} is published as {len(ds.urls)} file(s): give that many")
        for given, url in zip(files, ds.urls, strict=True):
            src = Path(given)
            if not src.exists():
                raise FileNotFoundError(f"{src}: file not found")
            target = raw_dir / url.rsplit("/", 1)[-1]
            shutil.copyfile(src, target)
            raw_paths.append(target)
        fetched = min(dt.datetime.fromtimestamp(Path(f).stat().st_mtime, dt.timezone.utc)
                      for f in files)  # fmt: skip
    else:
        for url in ds.urls:
            target = raw_dir / url.rsplit("/", 1)[-1]
            if refresh or not target.exists():
                target.write_bytes(_get(url))
            raw_paths.append(target)
        fetched = min(dt.datetime.fromtimestamp(p.stat().st_mtime, dt.timezone.utc)
                      for p in raw_paths)  # fmt: skip
    df, notes = ds.tidy(raw_paths)
    tidy_path = write_table(df, data_dir / f"{key}.csv")
    provenance = {
        "key": key,
        "title": ds.title,
        "publisher": ds.publisher,
        "page_url": ds.page_url,
        "source_urls": list(ds.urls),
        "licence": ds.licence,
        "licence_url": ds.licence_url,
        "attribution": ds.attribution,
        "description": ds.description,
        "downloaded_utc": fetched.replace(microsecond=0).isoformat(),
        "raw_files": [{"file": p.name, "sha256": _sha256(p)} for p in raw_paths],
        "rows": len(df),
        "columns": len(df.columns),
        "notes_removed_from_data": notes,
        "tidy_file": tidy_path.name,
    }
    if files:
        provenance["saved_by_hand"] = [Path(f).name for f in files]
    (data_dir / f"{key}.provenance.json").write_text(
        json.dumps(provenance, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    return tidy_path
