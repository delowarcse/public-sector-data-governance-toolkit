"""Starting a project (govkit init) and the one-command demo (govkit demo).

Both copy folders that ship with govkit. In a clone of the repository they
are examples/demo, data/sample and templates; in an installed package the
same folders are bundled inside it (see pyproject.toml), so the commands
work the same after `pip install`.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from govkit import deid, synth
from govkit import run as runner

HERE = Path(__file__).resolve().parent
FOLDERS = {
    "demo": ("_demo/examples/demo", "examples/demo"),
    "sample": ("_demo/data/sample", "data/sample"),
    "templates": ("_templates", "templates"),
}


def bundled(name: str) -> Path:
    """A folder that ships with govkit, from the installed package or the clone."""
    packaged, in_clone = FOLDERS[name]
    for path in (HERE / packaged, HERE.parents[1] / in_clone):
        if path.is_dir():
            return path
    raise FileNotFoundError(f"the {name} folder that ships with govkit is missing; reinstall "
                            "govkit")  # fmt: skip


# Written by init rather than shipped as a file, because packaging tools treat
# dotfiles inconsistently.
GITIGNORE = """# Reports quote values from the data, and a key links pseudonyms back to
# people: keep both out of version control. Add every data file that holds
# personal information here too.
outputs/
keys/
*.key
"""


def init(target: str | Path) -> list[Path]:
    """A starter project: a working example to adapt, and blank templates."""
    target = Path(target)
    if target.exists() and any(target.iterdir()):
        raise ValueError(f"{target} is not empty: choose a new folder for the project")
    src = bundled("templates")
    shutil.copytree(src / "starter", target, dirs_exist_ok=True)
    shutil.copytree(src, target / "templates", ignore=shutil.ignore_patterns("starter"),
                    dirs_exist_ok=True)  # fmt: skip
    (target / ".gitignore").write_text(GITIGNORE, encoding="utf-8", newline="\n")
    return sorted(p for p in target.rglob("*") if p.is_file())


def demo(target: str | Path = "govkit-demo") -> runner.RunResult:
    """Lay out the demo catalogue, generate its synthetic data and key, and run everything."""
    target = Path(target)
    shutil.copytree(bundled("demo"), target, dirs_exist_ok=True)
    shutil.copytree(bundled("sample"), target / "data" / "sample", dirs_exist_ok=True)
    synth.write(target / "data" / "synthetic")
    key = target / "keys" / "pseudonym.key"
    if not key.exists():  # an existing key keeps the pseudonyms of earlier runs
        deid.make_key(key)
    return runner.run(target / "govkit.yaml")
