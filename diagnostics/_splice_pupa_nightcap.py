"""The nightcap is a hat, and a hat is worn when it is put on.

The clothes are one layer over the body and only the ones that belong
to the costume she is wearing are shown -- but the list of things that
are hidden by default did not have the nightcap in it, so she wore it
in every costume at once.
"""

from __future__ import annotations

import pathlib

CSS = pathlib.Path(__file__).resolve().parent.parent / "campus_pu" / "api" / "web" / "styles.css"

MARKER = ".pupa-hat-nightcap,\n.pupa-badge,"

OLD = """.pupa-hat,
.pupa-hat-party,
.pupa-badge,"""

NEW = """.pupa-hat,
.pupa-hat-party,
.pupa-hat-nightcap,
.pupa-badge,"""


def main() -> int:
    raw = CSS.read_bytes().decode("utf-8")
    text = raw.replace("\r\n", "\n")
    if MARKER in text:
        print("already done")
        return 0
    if text.count(OLD) != 1:
        raise SystemExit("the list of hidden things could not be found: the file has changed")
    text = text.replace(OLD, NEW, 1)
    CSS.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    print(f"{CSS}: 1 change")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
