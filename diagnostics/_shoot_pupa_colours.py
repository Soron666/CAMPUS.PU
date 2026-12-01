"""What colour is each part of PUPA, and does she still read as a cat?

The student judges the cat by eye, and the eye needs a picture: "both legs
and both arms the same colour, and the tail the same colour" is a change
to the drawing, not to a variable.

So this photographs her in **all three poses** -- standing, sleeping (the
loaf) and held (the carried pose, where a paw comes up over her face) --
and says what colour each part is **computed** to be, which is the part
that cannot be argued with.

Usage:
    python diagnostics/_shoot_pupa_colours.py [out-folder]
"""

from __future__ import annotations

import pathlib
import sys
import tempfile

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

BASE = "http://127.0.0.1:8077"

#: The poses she has, and the rules that put her in it.
#:
#: The app gives her a state of its own accord and takes it back again, so
#: asking for a pose by class is asking to be overruled.  The rules below
#: are the same ones the app's own states use, written down here as rules
#: that cannot be overruled.
POSES = (
    (
        "standing",
        """
        .pupa .pupa-loaf { opacity: 0 !important; }
        .pupa .pupa-stand { opacity: 1 !important; }
        """,
    ),
    (
        "sleeping",
        """
        .pupa .pupa-stand { opacity: 0 !important; }
        .pupa .pupa-loaf { opacity: 1 !important; }
        .pupa .pupa-zzz { display: block !important; }
        """,
    ),
    (
        "held",
        """
        .pupa .pupa-stand { opacity: 1 !important; }
        .pupa .pupa-loaf { opacity: 0 !important; }
        .pupa .pupa-carried-leg { display: block !important; }
        .pupa .pupa-leg-front,
        .pupa .pupa-leg-back { display: none !important; }
        .pupa .pupa-carried-arm-out,
        .pupa .pupa-carried-paw-up { display: block !important; }
        """,
    ),
)

#: The parts whose colour the student is talking about, and the class
#: that decides each of them.
PARTS = (
    ("the body", ".cat-body"),
    ("the near arm", ".pupa-arm-front .cat-limb"),
    ("the far arm", ".pupa-arm-back .cat-limb"),
    ("the near paw", ".pupa-arm-front .cat-paw-pad"),
    ("the far paw", ".pupa-arm-back .cat-paw-pad"),
    ("the near leg", ".pupa-leg-front .cat-limb"),
    ("the far leg", ".pupa-leg-back .cat-limb"),
    ("the near foot", ".pupa-leg-front .cat-foot"),
    ("the far foot", ".pupa-leg-back .cat-foot"),
    ("the tail", ".cat-tail-stem"),
    ("the tail tip", ".cat-tail-tip"),
    ("the carried paw", ".pupa-carried-paw-face .cat-paw-pad"),
    ("the carried arm", ".pupa-carried-paw-up .cat-limb"),
)

#: The colours the drawing uses.
VARIABLES = (
    "--cat-fur",
    "--cat-fur-dark",
    "--cat-belly",
    "--cat-line",
)


def colours_of(page) -> dict:
    """The computed colour of every part, and the value of every colour."""

    return page.evaluate(
        """(parts) => {
            const out = { variables: {}, parts: {} };
            const root = getComputedStyle(document.getElementById('pupa'));
            for (const name of %s) {
                out.variables[name] = root.getPropertyValue(name).trim();
            }
            for (const [label, selector] of parts) {
                const node = document.querySelector(selector);
                if (!node) { out.parts[label] = "not on the page"; continue; }
                const style = getComputedStyle(node);
                const filled = style.fill !== "none" ? style.fill : style.stroke;
                out.parts[label] = filled;
            }
            return out;
        }"""
        % str(list(VARIABLES)),
        [[label, selector] for label, selector in PARTS],
    )


def pose_up(page, rules: str) -> None:
    """Put her in a pose and let the drawing settle."""

    page.evaluate(
        """(rules) => {
            let style = document.getElementById('pupa-pose');
            if (!style) {
                style = document.createElement('style');
                style.id = 'pupa-pose';
                document.head.appendChild(style);
            }
            style.textContent = rules;
        }""",
        rules,
    )
    page.wait_for_timeout(900)


def enlarge_and_shoot(page, path: pathlib.Path, scale: float = 2.6) -> None:
    """Photograph the cat, enlarged, wherever she is on the page."""

    page.evaluate(
        """(scale) => {
            const svg = document.querySelector('#pupa svg.pupa-art');
            if (!svg) return;
            const box = svg.getBoundingClientRect();
            svg.dataset.wasWidth = svg.style.width;
            svg.dataset.wasHeight = svg.style.height;
            svg.style.width = (box.width * scale) + 'px';
            svg.style.height = (box.height * scale) + 'px';
        }""",
        scale,
    )
    page.wait_for_timeout(700)
    svg = page.query_selector("#pupa svg.pupa-art")
    if svg is None:
        return
    svg.scroll_into_view_if_needed()
    page.wait_for_timeout(300)
    svg.screenshot(path=str(path))
    # Put her back the size she was.
    page.evaluate(
        """() => {
            const svg = document.querySelector('#pupa svg.pupa-art');
            if (!svg) return;
            svg.style.width = svg.dataset.wasWidth || '';
            svg.style.height = svg.dataset.wasHeight || '';
        }"""
    )
    page.wait_for_timeout(200)


def main() -> int:
    folder = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(tempfile.gettempdir())
    folder.mkdir(parents=True, exist_ok=True)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(viewport={"width": 1320, "height": 900})
        page = context.new_page()
        page.goto(BASE + "/", wait_until="domcontentloaded")
        page.wait_for_timeout(2500)

        for name, rules in POSES:
            pose_up(page, rules)
            print(f"\n-- {name} --")
            data = colours_of(page)
            for label, _ in PARTS:
                print(f"   {label:<16} {data['parts'].get(label, '?')}")
            enlarge_and_shoot(page, folder / f"pupa-{name}.png")

        print("\nthe colours the drawing uses:")
        data = colours_of(page)
        for name, value in data["variables"].items():
            print(f"   {name:<16} {value or '(not set here)'}")

        context.close()
        browser.close()
    print("\nwrote", folder)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
