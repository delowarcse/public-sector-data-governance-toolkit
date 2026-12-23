import json
import re

import pytest

from govkit import catalogue, metadata
from govkit.catalogue import Record


@pytest.fixture(scope="module")
def pages(demo_dir, tmp_path_factory):
    from govkit import run

    out = tmp_path_factory.mktemp("cat")
    r = run.run(demo_dir / "govkit.yaml", out=out)
    return out / "catalogue", r


def _jsonld(html: str) -> dict:
    found = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
    return json.loads(found.group(1))


def test_index_lists_every_dataset(pages):
    cat, r = pages
    html = (cat / "index.html").read_text(encoding="utf-8")
    for rec in r.records:
        assert rec.md.title in html and f'href="datasets/{rec.md.id}.html"' in html
    assert "updated yearly" in html and "4 / 4" in html
    assert len(_jsonld(html)["dcat:dataset"]) == 4
    dcat = json.loads((cat / "catalogue.jsonld").read_text(encoding="utf-8"))
    assert dcat["@type"] == "dcat:Catalog" and len(dcat["dcat:dataset"]) == 4


def test_pages_for_data_that_is_not_public_hide_values(pages):
    cat, _ = pages
    html = (cat / "datasets" / "student-services-synthetic.html").read_text(encoding="utf-8")
    assert "Example values are not shown" in html
    assert "not shown: personal information" in html
    # The planted birth date in the future would otherwise show as the range's end.
    assert "2071-" not in html and "one of: F, M, X" in html
    assert "k-anonymity with k = 5" in html
    assert _jsonld(html)["dct:identifier"] == "student-services-synthetic"
    public = (cat / "datasets" / "child-care-programs-2026-09.html").read_text(encoding="utf-8")
    assert '<th scope="col">Example</th>' in public


def test_text_is_escaped(demo_dir, tmp_path):
    md = metadata.load(demo_dir / "metadata" / "child_care.yaml")
    md = md.model_copy(update={"title": "Fees <b>&</b> more",
                               "description": "Ends early </script> here"})  # fmt: skip
    catalogue.build([Record(md)], tmp_path)
    html = (tmp_path / "datasets" / f"{md.id}.html").read_text(encoding="utf-8")
    assert "Fees &lt;b&gt;&amp;&lt;/b&gt; more" in html
    assert "Ends early <\\/script> here" in html
    assert "not checked" in html and "Not checked." in html
