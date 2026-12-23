"""Write docs/cli.md from the command line parser, so the reference cannot drift.

python scripts/cli_reference.py            # rewrite docs/cli.md
python scripts/cli_reference.py --check    # exit 1 if docs/cli.md is out of date
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "cli.md"

INTRO = """# Commands

Every command prints what it found and where it wrote its reports. Each one
exits with status 0 when it worked and 2 when it could not run (the message
says what to fix). These exit with status 1 when they ran and found a
problem, so a script or a CI job can stop on it:

| Command | Exits with status 1 when |
|---|---|
| `govkit pii-scan` | `--fail-on` is given and that kind of personal information is found |
| `govkit validate-metadata` | a file has errors, or warnings too with `--strict` |
| `govkit quality` | `--fail-under` is given and the overall score is lower |
| `govkit deidentify` | the plan's k cannot be met within its suppression limit |
| `govkit run`, `govkit demo` | a gate in the run file fails |

When `govkit deidentify` misses its k, it writes no data file.

Paths can point at CSV, TSV, Excel, Parquet, DuckDB and SQLite files. For
an Excel file, `--sheet` picks the sheet; for a DuckDB or SQLite file,
`--table` picks the table.

This page is generated from the command line parser by
`scripts/cli_reference.py`.
"""


# The order a reader meets the commands in: the whole workflow first, then
# each tool, then the helpers.
ORDER = [
    "init", "run", "demo", "pii-scan", "validate-metadata", "schema", "dictionary", "quality",
    "minimize", "deidentify", "keygen", "pia-draft", "app", "synth", "download",
]  # fmt: skip


def _subcommands(parser: argparse.ArgumentParser):
    sub = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    helps = {c.dest: c.help for c in sub._choices_actions}
    if set(helps) != set(ORDER):
        raise SystemExit(f"update ORDER in {__file__}: the parser has {sorted(helps)}")
    for name in ORDER:
        yield name, helps[name], sub.choices[name]


def _cell(text: str) -> str:
    return str(text).replace("|", "\\|")


def _usage(p: argparse.ArgumentParser) -> str:
    first, *rest = p.format_usage().strip().splitlines()
    # Continuation lines are indented to sit under the text after "usage: ".
    pad = len("usage: ")
    return "\n".join([first.removeprefix("usage: "), *(line[pad:] for line in rest)])


def _label(action: argparse.Action) -> str:
    if not action.option_strings:
        return f"`{action.metavar or action.dest}`"
    label = ", ".join(f"`{o}`" for o in action.option_strings)
    if action.choices:
        return label + " " + "{" + ",".join(str(c) for c in action.choices) + "}"
    if action.nargs == 0:
        return label
    return label + " " + (action.metavar or action.dest.upper())


def render() -> str:
    # argparse wraps usage lines to the terminal width; fix it so the page is
    # the same on every computer.
    os.environ["COLUMNS"] = "100"
    from govkit.cli import build_parser

    lines = [INTRO]
    for name, help_text, p in _subcommands(build_parser()):
        lines += [f"## govkit {name}", "", help_text[0].upper() + help_text[1:] + ".", ""]
        lines += ["```text", _usage(p), "```", ""]
        rows = []
        for action in p._actions:
            if isinstance(action, argparse._HelpAction):
                continue
            text = action.help or ""
            if action.default not in (None, False, argparse.SUPPRESS) and "default" not in text:
                text += f" (default: {action.default})"
            rows.append(f"| {_cell(_label(action))} | {_cell(text)} |")
        if rows:
            lines += ["| Argument | Meaning |", "|---|---|", *rows, ""]
    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="exit 1 if docs/cli.md is out of date")
    args = ap.parse_args()
    text = render()
    if args.check:
        current = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
        if current != text:
            print("docs/cli.md is out of date: run python scripts/cli_reference.py")
            return 1
        return 0
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
