"""What is the white block above the chat box?

The strip that carries the live suggestion was un-boxed, and the
welcome cards were turned into rules, but the student says the white
block is still there.  So this measures it: every visible box above
the composer is listed with its background, its border and its shadow,
and the biggest white thing is named.

The measurement is done in a real browser on the running service.
"""

from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import urllib.request

BASE = "http://127.0.0.1:8077"
EMAIL = "campus.pu.check@gmail.com"
PASSWORD = "campus-pu-check-hunter2"
TMP = pathlib.Path(tempfile.gettempdir())


def sign_in() -> str:
    request = urllib.request.Request(
        BASE + "/login",
        data=json.dumps({"email": EMAIL, "password": PASSWORD}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        response.read()
        for header in response.headers.get_all("Set-Cookie") or []:
            if header.startswith("campus_pu_session="):
                return header.split(";")[0].split("=", 1)[1]
    raise SystemExit("the service did not give a session cookie")


def main() -> int:
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
    from campus_pu.util import ensure_ascii_stream

    ensure_ascii_stream()
    from playwright.sync_api import sync_playwright

    cookie = sign_in()
    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=False)
        context = browser.new_context(viewport={"width": 1200, "height": 900})
        context.add_cookies(
            [
                {
                    "name": "campus_pu_session",
                    "value": cookie,
                    "domain": "127.0.0.1",
                    "path": "/",
                }
            ]
        )
        page = context.new_page()
        page.goto(BASE + "/", wait_until="domcontentloaded")
        page.wait_for_timeout(1800)

        # Put something in the composer so the live suggestion is there,
        # and make the cat say something so her bubble is on the screen
        # too: a bubble is a white box as well.
        page.type("#input", "asignments", delay=60)
        page.wait_for_timeout(1500)
        page.evaluate(
            """() => {
                var bubble = document.querySelector('.pupa-bubble');
                if (bubble) {
                    bubble.textContent = 'Hello. Ask me anything about your record.';
                    bubble.style.opacity = '1';
                    bubble.style.visibility = 'visible';
                }
            }"""
        )
        page.wait_for_timeout(400)

        boxes = page.evaluate(
            """() => {
                var composer = document.querySelector('.composer');
                if (!composer) return {error: 'no composer'};
                var top = composer.getBoundingClientRect().top;
                var found = [];
                var nodes = document.querySelectorAll('body *');
                for (var i = 0; i < nodes.length; i++) {
                    var node = nodes[i];
                    if (node.closest('.composer')) continue;
                    var rect = node.getBoundingClientRect();
                    if (rect.width < 40 || rect.height < 18) continue;
                    if (rect.bottom > top + 2) continue;
                    if (rect.top < 0) continue;
                    var style = getComputedStyle(node);
                    if (style.display === 'none' || style.visibility === 'hidden') continue;
                    if (style.opacity === '0') continue;
                    var background = style.backgroundColor;
                    var transparent = background === 'rgba(0, 0, 0, 0)' || background === 'transparent';
                    var shadow = style.boxShadow && style.boxShadow !== 'none';
                    var border = style.borderTopWidth !== '0px'
                        || style.borderBottomWidth !== '0px'
                        || style.borderLeftWidth !== '0px'
                        || style.borderRightWidth !== '0px';
                    if (transparent && !shadow && !border) continue;
                    found.push({
                        tag: node.tagName.toLowerCase(),
                        cls: node.className && node.className.baseVal !== undefined
                            ? node.className.baseVal
                            : String(node.className || ''),
                        id: node.id || '',
                        background: background,
                        shadow: shadow ? style.boxShadow : '',
                        border: border ? style.borderTopWidth + ' ' + style.borderColor : '',
                        top: Math.round(rect.top),
                        left: Math.round(rect.left),
                        width: Math.round(rect.width),
                        height: Math.round(rect.height),
                        text: String(node.textContent || '').trim().slice(0, 70)
                    });
                }
                return {found: found};
            }"""
        )
        print("everything with a surface above the chat box:")
        for box in boxes.get("found", []):
            print(
                "  %-22s %-26s bg=%s shadow=%s border=%s at (%s,%s) %sx%s"
                % (
                    box["cls"] or box["tag"],
                    box["id"],
                    box["background"],
                    "yes" if box["shadow"] else "no",
                    box["border"] or "none",
                    box["left"],
                    box["top"],
                    box["width"],
                    box["height"],
                )
            )
            if box["text"]:
                print("      text:", box["text"])

        page.screenshot(path=str(TMP / "campus-pu-above.png"))
        print("a picture is in:", TMP / "campus-pu-above.png")
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
