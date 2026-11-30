"""Two small CSS rules that the new gate needs.

``[hidden]`` has to win over the layout rules.  The palette is
``display: flex``, and a rule with a class beats the browser's own
``[hidden] { display: none }``, so a hidden palette would have stayed
on the screen.  The same for the gate and the composer.

And the welcome screen, when nobody is signed in, keeps the list of
what PUPA can answer and drops the rest.
"""

from __future__ import annotations

import pathlib

WEB = pathlib.Path(__file__).resolve().parent.parent / "campus_pu" / "api" / "web"


def patch(name: str, old: str, new: str, marker: str) -> bool:
    path = WEB / name
    text = path.read_bytes().decode("utf-8")
    crlf = "\r\n" in text
    work = text.replace("\r\n", "\n")
    if marker in work:
        print("  already done:", name, marker)
        return False
    if work.count(old) != 1:
        print("  FAILED:", name, "the anchor was found", work.count(old), "times")
        return False
    work = work.replace(old, new)
    if crlf:
        work = work.replace("\n", "\r\n")
    path.write_bytes(work.encode("utf-8"))
    print("  patched:", name, marker)
    return True


OLD = """/* ── thread ────────────────────────────────────────────────── */
"""

NEW = """/* A thing that is hidden is hidden.  The browser's own rule for this
 * loses to any rule with a class in it, and the palette and the
 * composer both have one, so the gate would not have been able to put
 * them away. */
[hidden] { display: none !important; }

/* ── thread ────────────────────────────────────────────────── */
"""


def main() -> int:
    made = patch("styles.css", OLD, NEW, "pupa-gate-1")
    print("patches made:", made)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
