from __future__ import annotations

from pathlib import Path

import pytest

from govkit import deid, synth

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "data" / "sample"


@pytest.fixture(scope="session")
def synthetic():
    """The synthetic student services data and the truth for its notes (default seed)."""
    return synth.generate()


@pytest.fixture(scope="session")
def synthetic_dir(tmp_path_factory, synthetic):
    out = tmp_path_factory.mktemp("synthetic")
    synth.write(out)
    return out


DEMO = ROOT / "examples" / "demo"


@pytest.fixture(scope="session")
def demo_dir(tmp_path_factory):
    """The demo folder as `govkit demo` lays it out: configs, sample data, synthetic data."""
    import shutil

    out = tmp_path_factory.mktemp("demo")
    shutil.copytree(DEMO, out, dirs_exist_ok=True)
    shutil.copytree(SAMPLE, out / "data" / "sample")
    synth.write(out / "data" / "synthetic")
    deid.make_key(out / "keys" / "pseudonym.key")
    return out
