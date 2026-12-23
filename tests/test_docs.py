import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _script(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_command_reference_matches_the_parser():
    # Regenerate with: python scripts/cli_reference.py
    ref = _script("cli_reference")
    assert ref.OUT.read_text(encoding="utf-8") == ref.render()


def test_docs_are_plain_ascii_and_avoid_banned_words():
    for path in [*sorted((ROOT / "docs").glob("*.md")), ROOT / "README.md"]:
        text = path.read_text(encoding="utf-8")
        odd = sorted({c for c in text if ord(c) > 127})
        assert not odd, f"{path.name} has non-ASCII characters: {odd}"
        assert "lever" not in text.lower(), path.name
