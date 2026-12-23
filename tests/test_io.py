import sqlite3
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pytest

from govkit.io import DataError, read_table, read_upload, write_table


def test_csv_values_stay_as_written(tmp_path):
    path = tmp_path / "a.csv"
    path.write_text("code,date,remedy,note\n007,46057,-,NA\n012,,2026-01-05,\n", encoding="utf-8")
    df = read_table(path).frame
    assert df["code"].tolist() == ["007", "012"]
    assert df.loc[0, "date"] == "46057" and pd.isna(df.loc[1, "date"])
    assert df.loc[0, "remedy"] == "-"
    assert df.loc[0, "note"] == "NA"  # a placeholder is data to report, not a missing value


def test_tsv_and_windows_encoding(tmp_path):
    path = tmp_path / "a.tsv"
    path.write_bytes("name\tcity\nCaf\xe9\tCalgary\n".encode("cp1252"))
    t = read_table(path)
    assert t.frame.loc[0, "name"] == "Caf\u00e9" and t.encoding == "cp1252"


def test_excel_sheets(tmp_path):
    path = tmp_path / "a.xlsx"
    with pd.ExcelWriter(path) as xl:
        pd.DataFrame({"a": [1, 2]}).to_excel(xl, sheet_name="first", index=False)
        pd.DataFrame({"b": ["x"]}).to_excel(xl, sheet_name="second", index=False)
    assert read_table(path).frame.columns.tolist() == ["a"]
    t = read_table(path, sheet="second")
    assert t.frame.loc[0, "b"] == "x" and t.label == "a.xlsx [second]"
    with pytest.raises(DataError, match="no sheet named 'third'. Sheets: first, second"):
        read_table(path, sheet="third")


def test_old_excel_files(monkeypatch):
    # Workbooks saved by Excel 97 to 2003 are still common in public bodies.
    path = Path(__file__).parent / "data" / "programs.xls"
    t = read_table(path)
    assert t.frame.to_dict("list") == {
        "program": ["Story time", "Coding club"],
        "branch": ["Central", "North"],
        "seats": ["20", "12"],
    }
    assert t.sheet == "Programs"
    assert read_table(path, sheet="Notes").frame.columns.tolist() == ["made-up data for a test"]
    assert read_upload("programs.xls", path.read_bytes()).frame.equals(t.frame)

    def no_reader(*args, **kwargs):
        raise ImportError("Missing optional dependency 'xlrd'.")

    monkeypatch.setattr(pd, "ExcelFile", no_reader)
    with pytest.raises(DataError, match="pip install xlrd"):
        read_table(path)


def test_parquet_numbers_read_back_as_written(tmp_path):
    path = tmp_path / "a.parquet"
    pd.DataFrame({"n": [12.0, np.nan, 3.5], "s": ["x", None, "z"]}).to_parquet(path)
    df = read_table(path).frame
    assert df["n"].tolist()[0] == "12" and pd.isna(df["n"][1]) and df["n"][2] == "3.5"
    assert pd.isna(df["s"][1])


def test_database_tables(tmp_path):
    lite = tmp_path / "a.sqlite"
    con = sqlite3.connect(lite)
    con.execute("CREATE TABLE people (id INTEGER, email TEXT)")
    con.execute("INSERT INTO people VALUES (1, 'a@example.org')")
    con.commit()
    con.close()
    assert read_table(lite, table="people").frame.loc[0, "email"] == "a@example.org"
    duck = tmp_path / "a.duckdb"
    with duckdb.connect(str(duck)) as dcon:
        dcon.execute("CREATE TABLE t AS SELECT 5 AS n, 'x' AS s")
    assert read_table(duck, table="t").frame.loc[0, "n"] == "5"
    with pytest.raises(DataError, match="name one with --table"):
        read_table(duck)
    with pytest.raises(DataError, match="not a valid table name"):
        read_table(duck, table="t; drop")


def test_bad_inputs_say_what_to_fix(tmp_path):
    with pytest.raises(DataError, match="file not found"):
        read_table(tmp_path / "missing.csv")
    odd = tmp_path / "a.json"
    odd.write_text("{}", encoding="utf-8")
    with pytest.raises(DataError, match="unsupported file type '.json'"):
        read_table(odd)


def test_column_names_are_cleaned(tmp_path):
    path = tmp_path / "a.csv"
    path.write_text(" a  b ,,a  b\n1,2,3\n", encoding="utf-8")
    assert read_table(path).frame.columns.tolist() == ["a b", "column_2", "a b_2"]


def test_write_table(tmp_path):
    df = pd.DataFrame({"a": ["1", "2"]})
    assert write_table(df, tmp_path / "x" / "a.csv").read_text(encoding="utf-8") == "a\n1\n2\n"
    back = pd.read_parquet(write_table(df, tmp_path / "a.parquet"))
    assert back["a"].tolist() == ["1", "2"]


def test_uploads_are_read_from_memory(tmp_path):
    from io import BytesIO

    from govkit.io import read_upload

    t = read_upload("a.csv", "name,city\nZoe,Montr\xe9al\n".encode("cp1252"))
    assert t.frame.iloc[0].tolist() == ["Zoe", "Montr\xe9al"] and t.encoding == "cp1252"
    assert read_upload("a.tsv", b"x\ty\n1\t2\n").frame.columns.tolist() == ["x", "y"]
    frame = pd.DataFrame({"code": ["007", None], "n": [1.0, 2.5]})
    buf = BytesIO()
    frame.to_excel(buf, index=False, sheet_name="Data")
    t = read_upload("a.xlsx", buf.getvalue())
    assert t.sheet == "Data" and t.frame["code"].tolist()[0] == "007"
    buf = BytesIO()
    frame.to_parquet(buf)
    assert read_upload("a.parquet", buf.getvalue()).frame["n"].tolist() == ["1", "2.5"]
    with pytest.raises(DataError, match="unsupported file type '.json'"):
        read_upload("a.json", b"{}")
    with pytest.raises(DataError, match="cannot read the file"):
        read_upload("a.parquet", b"not parquet")
    assert not list(tmp_path.iterdir())
