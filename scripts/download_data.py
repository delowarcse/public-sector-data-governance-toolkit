"""Download the open datasets the full demo uses.

    python scripts/download_data.py            # all of them
    python scripts/download_data.py child_care # one of them

This is the same as `govkit download`. If the portal is down or blocks the
download, open the dataset's page in a browser (the URLs are in the README and
in `govkit/opendata.py`), save the file, and pass it in:

    govkit download --dataset child_care --file ~/Downloads/child-care-open-data-202609.csv
"""

from __future__ import annotations

import sys

from govkit.cli import main

if __name__ == "__main__":
    args = ["download"] + [a for key in sys.argv[1:] for a in ("--dataset", key)]
    raise SystemExit(main(args))
