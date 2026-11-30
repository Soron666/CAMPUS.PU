"""The loaf's proportions.

Two things were still wrong:

  * the mound was taller than it was wide, and a loaf is wider than
    it is tall -- that is what makes it a loaf and not a sitting cat;
  * the whiskers ran out past her cheeks like sticks.

The head, the paws, the collar, the bell and the tail stay where they
were put.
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


BODY_OLD = """                <path class="cat-loaf-body" d="M22 112 C 22 80 30 63 45 62 C 60 63 68 80 68 112 C 56 117 34 117 22 112 Z" />"""

BODY_NEW = """                <path class="cat-loaf-body" d="M20 112 C 20 84 29 69 45 68 C 61 69 70 84 70 112 C 57 117 33 117 20 112 Z" />"""

TAIL_OLD = """                  <path class="cat-tail-stem" d="M23 101 C 25 113 39 117 56 113 C 66 110 68 103 62 99.5 C 60 98 57.5 99 56.5 101" />
                  <circle class="cat-tail-tip" cx="56.5" cy="101" r="3.2" />"""

TAIL_NEW = """                  <path class="cat-tail-stem" d="M22 102 C 24 113 38 117 55 113 C 65 110 67 103 61 100 C 59 98.8 57 99.6 56 101.4" />
                  <circle class="cat-tail-tip" cx="56" cy="101.4" r="2.8" />"""

WHISKERS_OLD = """                    <path class="cat-whisker" d="M28 92 L20 90.5 M28 95 L20 96.5" />
                    <path class="cat-whisker" d="M46 92 L54 90.5 M46 95 L54 96.5" />"""

WHISKERS_NEW = """                    <path class="cat-whisker" d="M29 92.5 L23 91.5 M29 95 L23 96.5" />
                    <path class="cat-whisker" d="M45 92.5 L51 91.5 M45 95 L51 96.5" />"""


def main() -> int:
    made = 0
    made += patch("index.html", BODY_OLD, BODY_NEW, "pupa-loaf-4")
    made += patch("index.html", TAIL_OLD, TAIL_NEW, "pupa-loaf-5")
    made += patch("index.html", WHISKERS_OLD, WHISKERS_NEW, "pupa-loaf-6")
    print("patches made:", made)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
