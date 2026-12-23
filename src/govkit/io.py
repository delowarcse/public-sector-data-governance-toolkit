"""Read a table from a CSV, TSV, Excel, Parquet, DuckDB or SQLite file.

Every reader returns text: each value is kept exactly as written, so the
profiler and the quality rules see what is really in the file (a date stored
as 46057, a "-" standing in for a missing value) instead of what a parser
guessed. Only empty cells become missing values.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

import numpy as np
import pandas as pd

CSV_SUFFIXES = (".csv", ".txt")
TSV_SUFFIXES = (".tsv", ".tab")
EXCEL_SUFFIXES = (".xlsx", ".xlsm", ".xls")
PARQUET_SUFFIXES = (".parquet", ".pq")
DUCKDB_SUFFIXES = (".duckdb", ".ddb")
SQLITE_SUFFIXES = (".sqlite", ".sqlite3", ".db")
SUPPORTED = (
    CSV_SUFFIXES + TSV_SUFFIXES + EXCEL_SUFFIXES + PARQUET_SUFFIXES + DUCKDB_SUFFIXES
    + SQLITE_SUFFIXES
)  # fmt: skip


class DataError(Exception):
    """A data file that cannot be read. The message says what to fix."""


@dataclass
class Table:
    """A table read as text, with where it came from."""

    frame: pd.DataFrame
    path: Path
    sheet: str | None = None
    table: str | None = None
    encoding: str | None = None

    @property
    def label(self) -> str:
        part = self.sheet or self.table
        return f"{self.path.name} [{part}]" if part else self.path.name


def _as_text(df: pd.DataFrame) -> pd.DataFrame:
    """Every column as Python strings, with NaN only where a value is missing."""
    out = {}
    for col in df.columns:
        s = df[col]
        missing = s.isna()
        text = s.astype(str)
        if pd.api.types.is_float_dtype(s.dtype):
            # 12.0 read back from Parquet should look like the 12 that was written.
            whole = s.notna() & np.isfinite(s.fillna(0)) & (s.fillna(0) % 1 == 0)
            text = text.where(~whole, s[whole].astype("int64").astype(str))
        out[col] = text.where(~missing, np.nan).astype(object)
    return pd.DataFrame(out, index=df.index)


def _clean_columns(columns) -> list[str]:
    """Strip names, name the unnamed and make repeats unique, so every column can be addressed."""
    names: list[str] = []
    seen: dict[str, int] = {}
    for i, raw in enumerate(columns, start=1):
        name = " ".join(str(raw).split())
        if not name or name.lower().startswith("unnamed:"):
            name = f"column_{i}"
        if name in seen:
            seen[name] += 1
            name = f"{name}_{seen[name]}"
        else:
            seen[name] = 1
        names.append(name)
    return names


def _read_csv(source: Path | bytes, sep: str, name: str = "") -> tuple[pd.DataFrame, str]:
    # Spreadsheet exports from Windows are often cp1252 rather than UTF-8.
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            df = pd.read_csv(
                BytesIO(source) if isinstance(source, bytes) else source, sep=sep, dtype=str,
                keep_default_na=False, na_values=[""], encoding=encoding,
            )  # fmt: skip
            return df, encoding
        except UnicodeDecodeError:
            continue
    raise DataError(f"{name or source}: cannot decode the file as UTF-8 or Windows-1252 text")


def read_table(path: str | Path, sheet: str | None = None, table: str | None = None) -> Table:
    """Read one table. `sheet` picks an Excel sheet; `table` a table in a database file."""
    path = Path(path)
    if not path.exists():
        raise DataError(f"{path}: file not found")
    suffix = path.suffix.lower()
    encoding = None
    try:
        if suffix in CSV_SUFFIXES + TSV_SUFFIXES:
            df, encoding = _read_csv(path, "\t" if suffix in TSV_SUFFIXES else ",")
        elif suffix in EXCEL_SUFFIXES:
            try:
                sheets = pd.ExcelFile(path).sheet_names
            except ImportError as exc:
                # .xls needs xlrd, which a minimal install may lack.
                raise DataError(f"{path}: reading this kind of Excel file needs another "
                                f"package: pip install xlrd ({exc})") from None  # fmt: skip
            if sheet is not None and sheet not in sheets:
                raise DataError(f"{path}: no sheet named '{sheet}'. Sheets: {', '.join(sheets)}")
            df = pd.read_excel(
                path, sheet_name=sheet or 0, dtype=str, keep_default_na=False, na_values=[""]
            )
            sheet = sheet or sheets[0]
        elif suffix in PARQUET_SUFFIXES:
            df = _as_text(pd.read_parquet(path))
        elif suffix in DUCKDB_SUFFIXES + SQLITE_SUFFIXES:
            df = _read_database(path, suffix, table)
        else:
            raise DataError(
                f"{path}: unsupported file type '{suffix}'. Use CSV, TSV, Excel, Parquet, "
                "or a DuckDB or SQLite database with --table"
            )
    except DataError:
        raise
    except Exception as exc:  # the reader's own message is the most useful thing to show
        raise DataError(f"{path}: cannot read the file: {exc}") from exc
    df.columns = _clean_columns(df.columns)
    df = df.astype(object).where(df.notna(), np.nan)
    return Table(frame=df, path=path, sheet=sheet, table=table, encoding=encoding)


def read_upload(name: str, data: bytes, sheet: str | None = None) -> Table:
    """Read a table from memory, such as a file uploaded to the web app, without saving it."""
    suffix = Path(name).suffix.lower()
    encoding = None
    try:
        if suffix in CSV_SUFFIXES + TSV_SUFFIXES:
            df, encoding = _read_csv(data, "\t" if suffix in TSV_SUFFIXES else ",", name)
        elif suffix in EXCEL_SUFFIXES:
            book = pd.ExcelFile(BytesIO(data))
            sheet = sheet or book.sheet_names[0]
            df = pd.read_excel(book, sheet_name=sheet, dtype=str, keep_default_na=False,
                               na_values=[""])  # fmt: skip
        elif suffix in PARQUET_SUFFIXES:
            df = _as_text(pd.read_parquet(BytesIO(data)))
        else:
            raise DataError(f"{name}: unsupported file type '{suffix}'. Use CSV, TSV, Excel or "
                            "Parquet")  # fmt: skip
    except DataError:
        raise
    except Exception as exc:
        raise DataError(f"{name}: cannot read the file: {exc}") from exc
    df.columns = _clean_columns(df.columns)
    df = df.astype(object).where(df.notna(), np.nan)
    return Table(frame=df, path=Path(name), sheet=sheet, encoding=encoding)


def _read_database(path: Path, suffix: str, table: str | None) -> pd.DataFrame:
    if not table:
        raise DataError(f"{path}: a database file holds many tables: name one with --table")
    if not table.replace("_", "").replace(".", "").isalnum():
        raise DataError(f"{path}: '{table}' is not a valid table name")
    if suffix in SQLITE_SUFFIXES:
        # Python's own sqlite3 keeps this offline: DuckDB would download its
        # SQLite extension on first use.
        con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
        try:
            return _as_text(pd.read_sql_query(f'SELECT * FROM "{table}"', con))
        finally:
            con.close()
    import duckdb

    con = duckdb.connect(str(path), read_only=True)
    try:
        return _as_text(con.sql(f'SELECT * FROM "{table}"').df())
    finally:
        con.close()


def write_table(df: pd.DataFrame, path: str | Path) -> Path:
    """Write a CSV or Parquet file, choosing by suffix, creating the folder."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix.lower() in PARQUET_SUFFIXES:
        df.to_parquet(path, index=False)
    else:
        df.to_csv(path, index=False, lineterminator="\n")
    return path
