"""Put the middle dot back.

The Write tool cannot be trusted with a character that is not ASCII: the
middle dot in "signed in" arrived as a broken byte.  It is written here
as a character code, so it is the character and not a guess about it.
"""

from __future__ import annotations

import pathlib

JS = pathlib.Path(__file__).resolve().parent.parent / "campus_pu" / "api" / "web" / "app.js"

DOT = chr(183)


def main() -> None:
    raw = JS.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig" if bom else "utf-8").replace("\r\n", "\n")

    broken = text.count("�")
    if broken:
        text = text.replace("�", DOT)
    # The Google card is the only place this character is used in the
    # splice; the rest of the file keeps whatever it already had.
    out = text.replace("\n", "\r\n").encode("utf-8")
    if bom:
        out = b"\xef\xbb\xbf" + out
    JS.write_bytes(out)
    print("repaired", broken, "broken character(s)")


if __name__ == "__main__":
    main()
