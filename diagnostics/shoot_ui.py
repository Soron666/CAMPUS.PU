"""Take pictures of the new interface.

The logo and the theme are visual things, and a visual thing that has
never been looked at has not been checked.  This script opens the page
in a real browser and writes three pictures: the welcome screen, the
account panel, and the logo on its own.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from playwright.sync_api import sync_playwright  # noqa: E402

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8077"
OUT = Path(__file__).resolve().parent / "shots"
OUT.mkdir(exist_ok=True)


def main() -> int:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto(BASE, wait_until="networkidle")
        page.wait_for_timeout(1200)

        page.screenshot(path=str(OUT / "welcome.png"))
        print(f"wrote {OUT / 'welcome.png'}")

        # The logo on its own, on a white card, at a size where the
        # detail can be seen.  It is fetched from the service rather
        # than inlined, so that what is drawn is what the browser gets.
        page.goto(BASE + "/static/logo.svg")
        page.wait_for_timeout(600)
        page.screenshot(path=str(OUT / "logo.png"))
        print(f"wrote {OUT / 'logo.png'}")

        page.goto(BASE, wait_until="networkidle")
        page.wait_for_timeout(1000)
        page.click("#accountBtn")
        page.wait_for_timeout(1200)
        page.screenshot(path=str(OUT / "account.png"))
        print(f"wrote {OUT / 'account.png'}")

        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
