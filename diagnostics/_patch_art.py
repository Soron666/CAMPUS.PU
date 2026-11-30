"""Fix the drawing in surprise.py.

The art was written with the wrong number of backslashes, so the file
carried an invalid escape that Python warns about and the cat's ears
were wrong.

Every backslash in here is built with ``chr(92)`` rather than written
out.  That is not a style choice: a backslash written literally in a
file that is written by a tool can arrive as one backslash instead of
two, and a drawing of a cat is not worth losing a pair of ears over.
"""

from __future__ import annotations

import pathlib

PATH = pathlib.Path(__file__).resolve().parent.parent / "campus_pu" / "surprise.py"

B = chr(92)
BS = B + B

LINES = (
    ("gift", ("   /" + B + "   /" + B + "_/" + B, "  ( o.o )  ^", "   > ^ <  /|", "  _|   |_/ |")),
    (
        "confetti",
        ("  *  .  *  .", "   " + B + "  |  /", "  ( o.o )  *", "   > ^ <   .", "  _|   |_/ |"),
    ),
    ("sparkle", ("     " + B + " | /", "      o.o", "     > ^ <   *", "    _|   |_")),
)


def source_line(value: str) -> str:
    """One line of the drawing, as it is written in the Python file.

    Every backslash of the drawing is doubled on the way out, because a
    backslash in a Python string is an escape and a drawing is not.
    """

    return value.replace(B, BS) + BS + "n"


def block() -> str:
    """The art block, written out."""

    parts = ["_ART: tuple[tuple[str, str], ...] = ("]
    for name, lines in LINES:
        parts.append("    (")
        parts.append(f'        "{name}",')
        parts.append('        "```' + BS + 'n"')
        for line in lines:
            parts.append(f'        "{source_line(line)}"')
        parts.append('        "```",')
        parts.append("    ),")
    parts.append(")")
    return "\n".join(parts) + "\n"


def main() -> None:
    text = PATH.read_text(encoding="utf-8")
    start = text.index("_ART: tuple[tuple[str, str], ...] = (")
    end = text.index("\n)\n", start) + len("\n)\n")
    patched = text[:start] + block() + text[end:]
    PATH.write_text(patched, encoding="utf-8")
    print("patched", PATH)


if __name__ == "__main__":
    main()
