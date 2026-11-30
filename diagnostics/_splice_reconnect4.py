"""The password box on a connected card, stacked like the connect form.

The label and the box were put on the card as they are, so they sat on
one line and the box was too narrow to read the placeholder in.  They
go into a form box, and the placeholder says less.
"""

from __future__ import annotations

import pathlib

APP = pathlib.Path(__file__).resolve().parent.parent / "campus_pu" / "api" / "web" / "app.js"

MARKER = "your Google password, if you want to type it"

FIELDS_OLD = """      if (connectedFields) {
        // A connector that can be signed into again shows the field it
        // needs, so the student can hand the password over without
        // taking the connection apart first.
        connectedFields.forEach(function (item) {
          card.appendChild(item.label);
          card.appendChild(item.input);
        });
      }"""
FIELDS_NEW = """      if (connectedFields) {
        // A connector that can be signed into again shows the field it
        // needs, so the student can hand the password over without
        // taking the connection apart first.  The fields go into a form
        // box, because the card is narrow and a label beside its box
        // is unreadable there.
        var again2 = elFrom("div", "connector-form");
        connectedFields.forEach(function (item) {
          again2.appendChild(item.label);
          again2.appendChild(item.input);
        });
        card.appendChild(again2);
      }"""

PLACEHOLDER_OLD = """        ? [field("Google password", "googlePasswordAgain", "password",
            "your Google password -- leave it empty if the assistant still has it")]"""
PLACEHOLDER_NEW = """        ? [field("Google password", "googlePasswordAgain", "password",
            "your Google password, if you want to type it")]"""


def patch(text: str, old: str, new: str, name: str) -> tuple[str, bool]:
    """Make one change, once."""

    if new.strip() in text:
        return text, False
    if old not in text:
        raise SystemExit(f"the {name} could not be found: the file has changed")
    return text.replace(old, new, 1), True


def main() -> int:
    raw = APP.read_bytes().decode("utf-8")
    text = raw.replace("\r\n", "\n")
    made = 0
    for old, new, name in (
        (FIELDS_OLD, FIELDS_NEW, "connected fields"),
        (PLACEHOLDER_OLD, PLACEHOLDER_NEW, "the placeholder"),
    ):
        text, done = patch(text, old, new, name)
        made += 1 if done else 0
    if MARKER not in text:
        raise SystemExit("the placeholder was not put in")
    APP.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    print(f"{APP}: {made} change(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
