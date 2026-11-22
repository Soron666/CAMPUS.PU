"""Take pictures of the interface, signed in.

The unsigned pictures show the university questions being answered.  These
show the other half: the account panel with the connectors, and the
"your own record" strip that only appears once somebody is signed in.
"""

from __future__ import annotations

import sys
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
EMAIL = "shot-check@pu.edu.bd"


def purge(email: str) -> None:
    """Remove the account this script creates, so it can be run again."""

    import sqlite3

    from campus_pu.config import Settings

    database = Settings.from_env().accounts_db
    if not Path(database).exists():
        return
    connection = sqlite3.connect(str(database))
    try:
        rows = connection.execute(
            "SELECT id FROM users WHERE email = ?", (email,)
        ).fetchall()
        for (user_id,) in rows:
            for table in ("connectors", "sessions", "records"):
                connection.execute(f"DELETE FROM {table} WHERE user_id = ?", (user_id,))
            connection.execute("DELETE FROM users WHERE id = ?", (user_id,))
        connection.commit()
    finally:
        connection.close()


def main() -> int:
    purge(EMAIL)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})

        page.goto(BASE, wait_until="networkidle")
        page.wait_for_timeout(1000)

        # Sign up through the real form.
        page.click("#accountBtn")
        page.wait_for_timeout(800)
        page.fill("#signUpName", "Soron")
        page.fill("#signUpEmail", EMAIL)
        page.fill("#signUpPassword", "hunter2hunter2")
        page.click("#drawerBody button:has-text('Create account')")
        page.wait_for_function(
            "() => /Soron/.test(document.querySelector('#drawerBody').innerText)",
            timeout=30_000,
        )
        page.wait_for_timeout(1500)
        page.screenshot(path=str(OUT / "account-connected.png"))
        print(f"wrote {OUT / 'account-connected.png'}")

        # The welcome screen, signed in: the "your own record" strip.
        page.reload(wait_until="networkidle")
        page.wait_for_timeout(1500)
        page.screenshot(path=str(OUT / "welcome-signed-in.png"))
        print(f"wrote {OUT / 'welcome-signed-in.png'}")

        browser.close()
    purge(EMAIL)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
