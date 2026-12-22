"""Type checks and type guesses for columns read as text."""

from __future__ import annotations

import datetime as dt

import pandas as pd

BOOLEAN_WORDS = {"true", "false", "yes", "no", "y", "n", "t", "f", "0", "1"}
EXCEL_EPOCH = pd.Timestamp("1899-12-30")
TYPES = ("string", "integer", "number", "boolean", "date", "category", "identifier")


def present(values: pd.Series, missing_values: list[str] | tuple[str, ...] = ()) -> pd.Series:
    """The values that are filled in, as text, without placeholders such as "-" or "null"."""
    s = values.dropna().astype(str)
    s = s[s.str.strip() != ""]
    if missing_values:
        s = s[~s.isin(list(missing_values))]
    return s


def parse_dates(values: pd.Series, fmt: str | None = None) -> pd.Series:
    """Dates from text: ISO 8601 by default, a strftime pattern, or spreadsheet serial numbers."""
    s = values.astype(str)
    if fmt == "excel-serial":
        # Spreadsheets count days from 1899-12-30; the bound keeps a stray
        # phone number from becoming a date thousands of years away.
        n = pd.to_numeric(s, errors="coerce")
        n = n.where((n >= 1) & (n <= 2958465) & (n % 1 == 0))
        return EXCEL_EPOCH + pd.to_timedelta(n, unit="D")
    if fmt:
        return pd.to_datetime(s, format=fmt, errors="coerce")
    ok = s.str.fullmatch(r"\d{4}-\d{2}-\d{2}([T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?)?")
    out = pd.to_datetime(s.where(ok), format="ISO8601", errors="coerce")
    return out


def conforms(values: pd.Series, ftype: str, fmt: str | None = None) -> pd.Series:
    """For each filled-in value (as `present` returns them), whether it fits the type."""
    s = values.astype(str)
    if ftype == "integer":
        return s.str.fullmatch(r"[+-]?\d+")
    if ftype == "number":
        return pd.to_numeric(s, errors="coerce").notna()
    if ftype == "boolean":
        return s.str.lower().isin(BOOLEAN_WORDS)
    if ftype == "date":
        return parse_dates(s, fmt).notna()
    return pd.Series(True, index=s.index)


def infer_type(values: pd.Series) -> str:
    """A best guess at a column's type, for a draft dictionary that a person then corrects."""
    s = present(values)
    if s.empty:
        return "string"
    for ftype in ("integer", "number", "date"):
        if conforms(s, ftype).all():
            if ftype == "integer" and set(s.unique()) <= {"0", "1"}:
                return "boolean"
            return ftype
    if s.str.lower().isin(BOOLEAN_WORDS - {"0", "1"}).all():
        return "boolean"
    distinct = s.nunique()
    if distinct <= 25 and distinct <= 0.5 * len(s):
        return "category"
    if distinct == len(s) and s.str.fullmatch(r"[A-Za-z0-9_-]{6,}").all():
        return "identifier"
    return "string"


def as_date(value) -> dt.date | None:
    if value is None or value is pd.NaT:
        return None
    return pd.Timestamp(value).date()
