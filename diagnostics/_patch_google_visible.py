"""A password box that cannot say whether it is seen is taken as seen.

The reader was told to skip a password box it cannot see -- a hidden
box is not a box that is being asked for.  But it also threw the box
away when the box could not answer the question at all, and a box that
cannot answer is not a box that is hidden: it is a box on a page that
will not say.

The reader is here to answer the page, and a page that will not say is
not a page to be argued with.  So the box is only put away when the
page says, in as many words, that it is hidden.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")
PAGES = ROOT / "campus_pu" / "integrations" / "google_pages.py"

EDITS: list[tuple[str, str]] = [
    (
        """        if password_field is not None:
            try:
                # A password box that cannot be seen is not a box that
                # is being asked for.
                if not password_field.is_visible():
                    password_field = None
            except Exception:  # noqa: BLE001
                password_field = None
""",
        """        if password_field is not None:
            try:
                # A password box that cannot be seen is not a box that
                # is being asked for.  A box that cannot say whether it
                # is seen is taken as seen: the reader is here to answer
                # the page, and a page that will not say is not a page
                # to be argued with.
                if password_field.is_visible() is False:
                    password_field = None
            except Exception:  # noqa: BLE001 - a box that will not say is a box that is there
                pass
""",
    ),
]


def patch(path: pathlib.Path, edits: list[tuple[str, str]], marker: str) -> bool:
    """Apply the edits to one file, keeping the endings it already had."""
    raw = path.read_bytes()
    crlf = raw.count(b"\r\n") > raw.count(b"\n") / 2
    text = raw.decode("utf-8").replace("\r\n", "\n")
    if marker in text:
        print(f"{path.name}: already patched")
        return False
    for old, new in edits:
        if old not in text:
            print(f"{path.name}: NOT FOUND -- {old.splitlines()[0][:70]}")
            return False
        text = text.replace(old, new, 1)
    out = text.replace("\n", "\r\n") if crlf else text
    path.write_bytes(out.encode("utf-8"))
    print(f"{path.name}: patched ({len(edits)} edits)")
    return True


def main() -> int:
    ok = patch(PAGES, EDITS, "is taken as seen")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
