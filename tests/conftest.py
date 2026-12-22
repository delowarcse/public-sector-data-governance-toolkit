from __future__ import annotations

from pathlib import Path

import pytest

from govkit import synth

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
