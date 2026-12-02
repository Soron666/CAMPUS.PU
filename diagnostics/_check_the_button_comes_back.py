"""Does the button come back after it is pressed?

The student pressed "Show the code" once and the button never came
back: it was turned off when the request went out and it was only
turned on again when the request **failed**.  So after one successful
press the button was dead for the rest of the panel's life, and the
card looked broken rather than busy.

This presses it and watches: before the press, right after it, and
once the card has drawn itself again.

Usage:
    python diagnostics/_check_the_button_comes_back.py [out-folder]
"""

from __future__ import annotations

import pathlib
import sys
import tempfile

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

BASE = "http://127.0.0.1:8077"
STUDENT = "241000001@student.presidency.edu.bd"

BUTTON_STATE = """() => {
  const card = Array.from(document.querySelectorAll('.connector')).find(
    function (node) { return /your phone/i.test(node.textContent || ''); });
  if (!card) return { found: false };
  const button = Array.from(card.querySelectorAll('button')).find(
    function (node) { return /show the code/i.test(node.textContent || ''); });
  if (!button) return { found: true, button: false };
  return {
    found: true,
    button: true,
    disabled: !!button.disabled,
    hidden: !!button.hidden,
    text: (button.textContent || '').trim(),
  };
}"""


def main() -> int:
    folder = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(tempfile.gettempdir())
    folder.mkdir(parents=True, exist_ok=True)

    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings

    settings = Settings.from_env()
    store = AccountStore(
        pathlib.Path(settings.accounts_db),
        master_key=pathlib.Path(settings.accounts_key),
    )
    try:
        user = store.get_user_by_email(STUDENT)
        session = store.start_session(user)
    finally:
        store.close()
    print("signed in as", STUDENT)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(viewport={"width": 1180, "height": 1400})
        page = context.new_page()
        page.goto(BASE + "/", wait_until="domcontentloaded")
        page.wait_for_timeout(2500)
        page.context.add_cookies(
            [{
                "name": "campus_pu_session",
                "value": session,
                "domain": "127.0.0.1",
                "path": "/",
            }]
        )
        page.reload(wait_until="domcontentloaded")
        page.wait_for_timeout(3000)

        opened = page.evaluate(
            """() => {
                const buttons = Array.from(document.querySelectorAll('button, a'));
                const panel = buttons.find(function (node) {
                    return /account|your account|profile/i.test(node.textContent || '');
                });
                if (panel) { panel.click(); return panel.textContent.trim(); }
                return '';
            }"""
        )
        print("the panel button:", opened or "(not found)")
        page.wait_for_timeout(2000)

        before = page.evaluate(BUTTON_STATE)
        print("\n-- before the press --")
        print("  ", before)

        page.evaluate(
            """() => {
                const card = Array.from(document.querySelectorAll('.connector')).find(
                    function (node) { return /your phone/i.test(node.textContent || ''); });
                const button = Array.from(card.querySelectorAll('button')).find(
                    function (node) { return /show the code/i.test(node.textContent || ''); });
                button.click();
            }"""
        )
        print("\n-- pressed --")
        during = page.evaluate(BUTTON_STATE)
        print("  ", during)

        # The card draws itself again when the request is answered.
        page.wait_for_timeout(4000)
        after = page.evaluate(BUTTON_STATE)
        print("\n-- after the card drew itself again --")
        print("  ", after)

        card = page.query_selector(".connector:has-text('Your phone')")
        if card is not None:
            card.screenshot(path=str(folder / "the-button-comes-back.png"))
            print("wrote", folder / "the-button-comes-back.png")

        context.close()
        browser.close()

    ok = bool(after.get("button")) and not after.get("disabled")
    print("\nthe button is pressable again:", ok)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
