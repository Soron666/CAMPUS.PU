"""Where does the colour change in the column above the chat box?

The surface inventory names the candidates, but the student talks about
a *block*, and a block is a rectangle of one colour.  So this walks a
vertical line down the main column and prints the colour at every
change, which shows exactly where one flat rectangle stops and the next
one starts.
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
        page.type("#input", "asignments", delay=60)
        page.wait_for_timeout(1600)

        rows = page.evaluate(
            """() => {
                var composer = document.querySelector('.composer');
                var rect = composer.getBoundingClientRect();
                var limit = rect.top;

                // What is painted where?  Walk up from the point and take
                // the nearest ancestor that actually paints a colour.
                function paintedAt(x, y) {
                    var node = document.elementFromPoint(x, y);
                    while (node) {
                        var style = getComputedStyle(node);
                        var bg = style.backgroundColor;
                        if (bg && bg !== 'rgba(0, 0, 0, 0)' && bg !== 'transparent') {
                            return {
                                color: bg,
                                from: node.tagName.toLowerCase()
                                    + (node.id ? '#' + node.id : '')
                                    + (node.className && node.className.baseVal === undefined
                                        && node.className
                                        ? '.' + String(node.className).trim().split(/\\s+/).join('.')
                                        : '')
                            };
                        }
                        node = node.parentElement;
                    }
                    return {color: 'none', from: ''};
                }

                var out = [];
                var previous = null;
                for (var y = 0; y < limit; y += 4) {
                    var hit = paintedAt(1150, y);
                    if (!previous || hit.color !== previous.color || hit.from !== previous.from) {
                        out.push({y: y, color: hit.color, from: hit.from});
                        previous = hit;
                    }
                }
                return {composerTop: Math.round(limit), changes: out};
            }"""
        )
        print("the composer starts at y =", rows["composerTop"])
        print("the painted colour down the right-hand side of the column:")
        for change in rows["changes"]:
            print(
                "  y=%-5s %-28s %s"
                % (change["y"], change["color"], change["from"])
            )
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
