"""The govkit web app: the demo catalogue's results, and the tools to try on a table.

    govkit app        (or, in a clone: streamlit run app/streamlit_app.py)

Everything runs inside the app's own process. An uploaded file is read in
memory and never saved; it is gone when the page is closed. A hosted copy of
the app still runs on someone else's server, so it asks for open or made-up
data only: to check real personal information, run govkit on your own
computer.
"""

from __future__ import annotations

import secrets
import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

from govkit import __version__, deid, dictionary, pii, project
from govkit.io import DataError, read_upload
from govkit.run import RunResult

UPLOAD_WARNING = (
    "**Use open or made-up data only.** The file is read in this app's memory and is not "
    "saved, but a hosted app runs on a server you do not control. To check data that holds "
    "real personal information, install govkit and run `govkit pii-scan` on your own computer: "
    "it sends nothing anywhere."
)
QUASI_CHOICES = ["date_of_birth", "gender", "postal_code", "grade", "school", "city"]


@st.cache_resource(show_spinner="Laying out the demo and running every check (about 20 seconds)")
def demo_run() -> RunResult:
    # One copy per server process, in a temporary folder, as `govkit demo` lays it out.
    folder = Path(tempfile.mkdtemp(prefix="govkit-demo-"))
    return project.demo(folder / "demo")


@st.cache_data(show_spinner=False)
def _frame(dataset_id: str) -> pd.DataFrame:
    from govkit import quality
    from govkit.io import read_table

    rec = _record(dataset_id)
    md_path = Path(rec.validation.path)
    return read_table(quality.data_path(md_path, rec.md)).frame


def _show(df: pd.DataFrame) -> None:
    # Tall enough for every row of a short table; long ones scroll.
    st.dataframe(df, hide_index=True, width="stretch", height=min(35 * (len(df) + 1) + 3, 738))


def _record(dataset_id: str):
    return next(r for r in demo_run().records if r.md.id == dataset_id)


def _titles() -> dict[str, str]:
    return {r.md.id: r.md.title for r in demo_run().records}


def _pick_dataset(key: str) -> str:
    """A select box of the demo datasets; ?dataset=<id> in the address picks one."""
    titles = _titles()
    ids = list(titles)
    wanted = st.query_params.get("dataset")
    index = ids.index(wanted) if wanted in ids else 0
    return st.selectbox("Dataset", ids, index=index, format_func=titles.get, key=key)


def _choose_table(key: str):
    """A demo dataset, or an uploaded file: (frame, metadata or None, label) or None."""
    source = st.radio("Data", ["A demo dataset", "Upload a file"], horizontal=True, key=key)
    if source == "A demo dataset":
        chosen = _pick_dataset(key + "-ds")
        return _frame(chosen), _record(chosen).md, _titles()[chosen]
    st.warning(UPLOAD_WARNING)
    kinds = ["csv", "tsv", "xlsx", "xlsm", "xls", "parquet"]
    up = st.file_uploader("CSV, TSV, Excel or Parquet", type=kinds, key=key + "-up")
    if up is None:
        return None
    try:
        table = read_upload(up.name, up.getvalue())
    except DataError as exc:
        st.error(str(exc))
        return None
    return table.frame, None, up.name


def page_overview() -> None:
    r = demo_run()
    st.title("Data governance toolkit")
    st.markdown(
        "Checks a public body can run on its own data: **metadata** that follows a standard, "
        "**data dictionaries** built from the data, **quality rules** with scores, a **scan for "
        "personal information**, **de-identification** with a k-anonymity check, and a "
        "**draft privacy impact assessment**. This page shows the results on the demo "
        "catalogue: samples of three Alberta open datasets and one synthetic dataset of "
        "student records."
    )
    rows = []
    for rec in r.records:
        rows.append({
            "Dataset": rec.md.title,
            "Classification": rec.md.classification,
            "Rows": rec.rows,
            "Metadata checks": rec.status_text,
            "Quality score": rec.quality.score if rec.quality else None,
            "Personal information fields": sum(
                1 for f in rec.minimization.fields if f.personal_information
            ) if rec.minimization else 0,
        })  # fmt: skip
    cols = st.columns(4)
    cols[0].metric("Datasets", len(r.records))
    cols[1].metric("Fields described", sum(len(x.md.fields) for x in r.records))
    cols[2].metric("Quality rules run", sum(len(x.quality.rules) for x in r.records if x.quality))
    cols[3].metric("Gates passed", "all" if r.ok else f"{len(r.failures)} failed")
    _show(pd.DataFrame(rows))
    st.caption(f"Checks judged as of {r.today}. govkit {__version__}. The same results come from "
               "`govkit demo` on your own computer.")  # fmt: skip


def page_scan() -> None:
    st.title("Find personal information")
    st.write("The scanner reads column names and values, and looks inside free text for names, "
             "phone numbers, e-mail addresses, health and social insurance numbers, postal "
             "codes, addresses and dates of birth. Examples are masked.")  # fmt: skip
    picked = _choose_table("scan")
    if picked is None:
        return
    df, md, label = picked
    reviewed = [f.name for f in md.fields if f.personal_information == "none"] if md else []
    allow = st.multiselect("Columns reviewed and cleared for release", list(df.columns),
                           default=reviewed)  # fmt: skip
    result = pii.scan_frame(df, label, allow=allow)
    s = result.summary()
    c = st.columns(3)
    c[0].metric("Rows", f"{s['rows']:,}")
    c[1].metric("Flagged cells", f"{s['flagged_cells']:,}")
    c[2].metric("Most serious kind found", s["worst_category"] or "none")
    flagged = [{"Column": x.column, "Kind": x.pii_type, "Category": x.category,
                "Evidence": x.evidence, "Masked examples": ", ".join(x.examples),
                "Reviewed": x.column in allow} for x in result.columns if x.pii_type]  # fmt: skip
    st.subheader("Columns that hold personal information")
    if flagged:
        _show(pd.DataFrame(flagged))
    else:
        st.write("None found.")
    st.subheader("Personal information inside other columns")
    groups = pii._text_table(result)
    if groups:
        _show(pd.DataFrame(groups).rename(columns={
            "column": "Column", "pii_type": "Kind", "items": "Items", "rows": "Rows",
            "examples": "Masked examples"}))  # fmt: skip
    else:
        st.write("None found.")


def page_dictionary() -> None:
    st.title("Data dictionary")
    st.write("Built from the data and, for the demo datasets, merged with their metadata. "
             "An upload gets a draft: types are guessed and descriptions are blank.")  # fmt: skip
    picked = _choose_table("dict")
    if picked is None:
        return
    df, md, label = picked
    d = dictionary.build(df, md, title=label)
    hide = md is not None and md.classification != "public"
    table = pd.DataFrame([{
        "Field": e.field, "Type": e.type, "Description": e.description,
        "Values": "not shown" if hide and e.personal_information not in ("", "none")
        else e.values,
        "Missing": f"{e.missing_share * 100:.1f}%",
        "Personal information": e.personal_information,
        "Example": "" if hide else e.example,
    } for e in d.entries])  # fmt: skip
    _show(table)
    st.download_button("Download as Markdown", dictionary.markdown(d),
                       file_name=f"{Path(label).stem}.dictionary.md")  # fmt: skip
    if md is None:
        draft = dictionary.draft_metadata(d, label, Path(label).stem.lower().replace(" ", "-"))
        st.download_button("Download a metadata file to fill in", draft,
                           file_name=f"{Path(label).stem}.yaml")  # fmt: skip


def page_quality() -> None:
    st.title("Data quality")
    q = _record(_pick_dataset("quality-ds")).quality
    c = st.columns(3)
    c[0].metric("Score", f"{q.score} / 100")
    c[1].metric("Rules", len(q.rules))
    c[2].metric("Rules short of their threshold", len(q.failed))
    st.subheader("By dimension")
    dims = pd.DataFrame({"Dimension": list(q.dimensions), "Score": list(q.dimensions.values())})
    st.dataframe(dims, hide_index=True)
    st.subheader("Rules")
    rows = [{"Rule": x.id, "Dimension": x.dimension, "What it checks": x.description,
             "Rows checked": x.applies, "Failed": x.failed,
             "Result": "pass" if x.passed else "warning" if x.severity == "warning" else "fail",
             "Examples": "; ".join(x.examples)} for x in q.rules]  # fmt: skip
    order = {"fail": 0, "warning": 1, "pass": 2}
    table = pd.DataFrame(rows)
    _show(table.sort_values(["Result", "Rule"], key=lambda c: c.map(order) if c.name == "Result"
                            else c))  # fmt: skip
    st.caption("A rule's score is the share of rows that pass; a dimension's score is the mean "
               "of its rules; the overall score is the mean of the dimensions.")  # fmt: skip


def page_deid() -> None:
    st.title("De-identify a release")
    st.write("The synthetic student records, prepared for an outside evaluator. Choose the "
             "quasi-identifiers and k: govkit generalizes the quasi-identifiers one step at a "
             "time until few enough records sit in groups smaller than k, then suppresses "
             "those records.")  # fmt: skip
    rec = _record("student-services-synthetic")
    df = _frame(rec.md.id)
    base = Path(rec.validation.path).parent.parent / "deid"
    plan = deid.load_plan(base / "student_services.yaml")
    c = st.columns(3)
    k = c[0].slider("k", 2, 25, plan.k)
    limit = c[1].slider("Most records to suppress (%)", 0, 20, int(plan.max_suppression * 100))
    qis = c[2].multiselect("Quasi-identifiers", QUASI_CHOICES, default=plan.quasi_identifiers)
    fields = dict(plan.fields)
    for q in qis:
        if fields[q].action not in ("keep", "generalize"):
            fields[q] = deid.FieldPlan(action="keep")
    trial = plan.model_copy(update={"k": k, "max_suppression": limit / 100,
                                    "quasi_identifiers": qis, "fields": fields})  # fmt: skip
    if "key" not in st.session_state:
        st.session_state.key = secrets.token_hex(32).encode()  # this session only
    out, r = deid.apply(df, trial, rec.md, base=base, key=st.session_state.key)
    if r.kanon:
        kk = r.kanon
        m = st.columns(4)
        m[0].metric("k met", "yes" if kk.achieved else "no")
        m[1].metric("Records suppressed", f"{kk.suppressed_rows:,} ({kk.suppressed_share:.1%})")
        m[2].metric("Smallest group", kk.smallest_class)
        m[3].metric("Precision kept", f"{kk.precision:.0%}")
        st.write("Generalized to: " + ", ".join(f"{q} {lv}" for q, lv in kk.levels.items()))
        for dv in r.diversity:
            st.write(f"{dv.rows_in_uniform_classes:,} released rows are in groups where every "
                     f"record has the same {dv.field}.")  # fmt: skip
    else:
        st.info("With no quasi-identifiers, only the field actions apply.")
    st.subheader("The first rows of the release")
    st.dataframe(out.head(20), hide_index=True, width="stretch")
    st.caption("Pseudonyms use a key made for this browser session, so they change on reload.")


def page_pia() -> None:
    st.title("Draft privacy impact assessment")
    st.info("A draft for a privacy office to complete, not an assessment and not legal advice.")
    r = demo_run()
    draft = r.out / "pia" / "student-services-synthetic.pia-draft.md"
    text = draft.read_text(encoding="utf-8")
    st.download_button("Download the draft", text, file_name=draft.name)
    st.markdown(text.split("\n", 2)[2])


def main() -> None:
    st.set_page_config(page_title="Data governance toolkit", layout="wide")
    pages = [
        st.Page(page_overview, title="Overview", default=True),
        st.Page(page_scan, title="Find personal information", url_path="scan"),
        st.Page(page_dictionary, title="Data dictionary", url_path="dictionary"),
        st.Page(page_quality, title="Data quality", url_path="quality"),
        st.Page(page_deid, title="De-identify", url_path="deidentify"),
        st.Page(page_pia, title="Draft PIA", url_path="pia"),
    ]
    st.navigation(pages).run()
