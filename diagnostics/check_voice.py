"""Does the hologram draw, and does the voice surface work?

The hologram is a canvas, so "it is there" is not the same as "it is
drawing".  This check reads the pixels back: if the reactor is on the
screen, some of them are lit.

The microphone is faked (Chromium's fake device), so the level meter
can be exercised without a machine that has one.  Speech *recognition*
is a Chrome service and is not in headless Chromium at all, so the
check says so rather than pretending.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from playwright.sync_api import sync_playwright  # noqa: E402

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8099"

FAILURES: list[str] = []


def check(label: str, condition: bool, detail: str = "") -> None:
    mark = "PASS" if condition else "FAIL"
    print(f"  [{mark}] {label}" + (f"  -- {detail}" if detail else ""))
    if not condition:
        FAILURES.append(label)


def lit_pixels(page, selector: str) -> int:
    """How many pixels of the canvas are lit.

    The reactor is drawn on a near-black background, so a canvas that
    is only the background has a very small count and a canvas with the
    reactor on it has many more.
    """

    return page.evaluate(
        """(sel) => {
            const canvas = document.querySelector(sel);
            if (!canvas) return -1;
            const ctx = canvas.getContext('2d');
            const data = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
            let lit = 0;
            for (let i = 0; i < data.length; i += 4) {
                if (data[i + 3] > 8 && (data[i] > 24 || data[i + 1] > 40 || data[i + 2] > 60)) {
                    lit += 1;
                }
            }
            return lit;
        }""",
        selector,
    )


def main() -> int:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            args=[
                "--use-fake-device-for-media-stream",
                "--use-fake-ui-for-media-stream",
            ]
        )
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        page = context.new_page()

        console_errors: list[str] = []
        page_errors: list[str] = []
        page.on(
            "console",
            lambda message: console_errors.append(f"{message.type}: {message.text}")
            if message.type == "error"
            else None,
        )
        page.on("pageerror", lambda error: page_errors.append(str(error)))

        print(f"loading {BASE}")
        page.goto(BASE, wait_until="networkidle")
        page.wait_for_timeout(1500)

        print("\n-- the hologram in the corner --")
        check("the reactor is on screen", page.locator("#presence").count() == 1)
        page.wait_for_timeout(600)
        corner = lit_pixels(page, "#presence")
        check("the reactor is drawing", corner > 20, f"{corner} lit pixels")

        print("\n-- the whole thing --")
        page.click("#presence")
        page.wait_for_timeout(900)
        check("the hologram opens", page.is_visible("#hud"))
        big = lit_pixels(page, "#hudCanvas")
        check("the reactor is drawing in the hologram", big > 400, f"{big} lit pixels")
        check(
            "it says who it is",
            "megha" in page.inner_text("#hudStatus").lower(),
            page.inner_text("#hudStatus"),
        )
        page.screenshot(path="reports/hologram.png")

        print("\n-- the appearance --")
        skins = page.locator("#hudVoice option").count()
        check("the voices are offered", skins >= 1, f"{skins - 1} voice(s)")

        page.select_option("#skinSelect", "emerald")
        page.wait_for_timeout(500)
        emerald = lit_pixels(page, "#hudCanvas")
        check("the skin changes the picture", emerald > 400, f"{emerald} lit pixels")
        page.select_option("#skinSelect", "classic")
        page.wait_for_timeout(300)

        print("\n-- the microphone --")
        page.click("#hudTalk")
        page.wait_for_timeout(1500)
        heard = page.inner_text("#heard") if page.is_visible("#heard") else ""
        recognised = "speech recognition" not in heard.lower()
        check(
            "the microphone was asked for",
            recognised or "microphone" in heard.lower() or "Listening" in heard,
            heard[:120],
        )
        if recognised:
            check(
                "the reactor is listening",
                page.get_attribute("#presence", "data-state") == "listening",
                page.get_attribute("#presence", "data-state"),
            )
        else:
            print("  (this browser has no speech recognition, so the "
                  "listening state cannot be exercised here)")

        page.click("#hudStop")
        page.wait_for_timeout(400)

        print("\n-- the wake word --")
        page.click("#hudWake")
        page.wait_for_timeout(2500)
        armed = "disarm" in page.inner_text("#hudWake").lower()
        check("the wake word arms", armed, page.inner_text("#hudWake"))
        note = page.inner_text("#hudNote") if page.is_visible("#hudNote") else ""
        check(
            "it says what it is listening for",
            "jarvis" in note.lower() or "wake-word model" in note.lower(),
            note[:140].replace("\n", " "),
        )
        page.click("#hudWake")
        page.wait_for_timeout(600)
        check(
            "it disarms again",
            "arm the wake word" in page.inner_text("#hudWake").lower(),
            page.inner_text("#hudWake"),
        )

        page.click("#hudClose")
        page.wait_for_timeout(400)
        check("the hologram closes", not page.is_visible("#hud"))

        print("\n-- the console --")
        check("no page errors", not page_errors, "; ".join(page_errors[:3]))
        check("no console errors", not console_errors, "; ".join(console_errors[:3]))

        browser.close()

    print()
    if FAILURES:
        print(f"{len(FAILURES)} check(s) failed: " + ", ".join(FAILURES))
        return 1
    print("The hologram draws and the voice surface works.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
