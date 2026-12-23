"""Take the screenshots in docs/img: the web app's pages and the catalogue.

    govkit demo                      # writes govkit-demo/outputs/catalogue
    govkit app --headless --port 8501
    pip install playwright
    python scripts/screenshots.py --url http://localhost:8501

It drives an installed Edge or Chrome (--channel), so Playwright does not
need to download a browser.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from playwright.sync_api import sync_playwright

# Each page, and text from the end of it: the page is drawn once that text shows.
APP_PAGES = {
    "app-overview": ("", "Checks judged as of"),
    "app-scan": ("scan?dataset=student-services-synthetic", "inside other columns"),
    "app-quality": ("quality?dataset=student-services-synthetic", "A rule's score is"),
    "app-deidentify": ("deidentify", "Pseudonyms use a key"),
}
CATALOGUE_PAGES = {
    "catalogue-index": "index.html",
    "catalogue-dataset": "datasets/student-services-synthetic.html",
}
WIDTH = 1400

MAIN_HEIGHT = """() => {
  const block = document.querySelector('[data-testid="stMainBlockContainer"]');
  const main = document.querySelector('[data-testid="stMain"]');
  return Math.max(block ? block.scrollHeight : 0, main ? main.scrollHeight : 0);
}"""


def app_page(page, url: str, last_text: str, path: Path) -> None:
    page.set_viewport_size({"width": WIDTH, "height": 900})
    page.goto(url)
    page.get_by_text(last_text).wait_for(timeout=180_000)
    page.wait_for_timeout(1500)  # let the tables finish drawing
    # The app scrolls inside its main pane, so grow the window to the pane's height.
    height = min(int(page.evaluate(MAIN_HEIGHT)) + 40, 6000)
    page.set_viewport_size({"width": WIDTH, "height": height})
    page.wait_for_timeout(1000)
    page.screenshot(path=str(path))
    print(f"wrote {path}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--url", default="http://localhost:8501")
    ap.add_argument("--catalogue", type=Path, default=Path("govkit-demo/outputs/catalogue"))
    ap.add_argument("--out", type=Path, default=Path("docs/img"))
    ap.add_argument("--channel", default="msedge", help="msedge or chrome")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel=args.channel)
        page = browser.new_page(color_scheme="light")
        for name, (route, last_text) in APP_PAGES.items():
            url = f"{args.url.rstrip('/')}/{route}"
            app_page(page, url, last_text, args.out / f"{name}.png")
        for scheme in ("light", "dark"):
            page = browser.new_page(color_scheme=scheme, viewport={"width": 1280, "height": 900})
            for name, rel in CATALOGUE_PAGES.items():
                if scheme == "dark" and name != "catalogue-index":
                    continue
                path = args.out / f"{name}{'-dark' if scheme == 'dark' else ''}.png"
                page.goto((args.catalogue / rel).resolve().as_uri())
                page.screenshot(path=str(path), full_page=True)
                print(f"wrote {path}")
        browser.close()


if __name__ == "__main__":
    main()
