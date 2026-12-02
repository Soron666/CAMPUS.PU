"""Stop the reply saying the same thing twice.

The reply the student reads carried the record's own note in two places:

    The exam page of your SIMS could not be read (nothing was found there).

once as the last paragraph of the answer, and once more inside the "Your
connections" box under it.  The answerer already refuses to add a note
the answer carries -- see ``_the_note_is_already_said`` in
``campus_pu/grounding/answerer.py`` -- but the page had no such rule, so
the note the answer had already said was said again by the box.

The page now keeps the same rule: a note the answer already carries is
not shown again.  The answer comes first and it is the better sentence,
so the box keeps only the notes the answer does not carry -- and when
that leaves nothing, the box is not drawn at all.

This patch is atomic per file: if any ``old`` string is missing, the
file is not written.

Usage:
    python diagnostics/_patch_the_note_is_not_said_twice.py
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = ROOT / "campus_pu" / "api" / "web" / "app.js"

#: The file is CRLF, and every string here is built with "\r\n" so that
#: the patch matches the bytes that are really in the file.
NL = "\r\n"


def lines(*parts: str) -> str:
    """The parts as one CRLF block."""

    return NL.join(parts)


HELPER = lines(
    "  // Does the reply already carry this note?",
    "",
    "  // The model is shown the record's own note and often repeats it, so",
    "  // the answer and the \"Your connections\" box said the same sentence",
    "  // twice: \"The exam page of your SIMS could not be read (nothing was",
    "  // found there).\"  A reply that repeats itself reads as a fault in",
    "  // the reply.",
    "",
    "  // The whole note counts, and so does the note without the bracketed",
    "  // reason: a model that repeats a note usually repeats the sentence",
    "  // and drops the parenthesis.  This is the same rule the answerer",
    "  // keeps in Python, so the page and the payload agree.",
    "  function theNoteIsAlreadySaid(note, text) {",
    "    function plain(value) {",
    "      return String(value == null ? \"\" : value)",
    "        .toLowerCase()",
    "        .replace(/\\([^)]*\\)/g, \" \")",
    "        .replace(/[^a-z0-9 ]+/g, \" \")",
    "        .replace(/\\s+/g, \" \")",
    "        .trim();",
    "    }",
    "    var said = plain(text);",
    "    if (!said) return false;",
    "    var whole = plain(note);",
    "    if (whole && said.indexOf(whole) >= 0) return true;",
    "    var core = plain(String(note == null ? \"\" : note).split(\"(\")[0]);",
    "    return !!core && said.indexOf(core) >= 0;",
    "  }",
    "",
)

NOTES_OLD = lines(
    "      var notes = answer.personal_notes || state.personalNotes || [];",
    "      if (notes.length) {",
    "        body.appendChild(elFrom(\"div\", \"notice notice-info\",",
    "          '<span class=\"notice-label\">Your connections</span>' +",
    "          notes.map(escapeHtml).join(\"<br>\")));",
    "      }",
)

NOTES_NEW = lines(
    "      var notes = answer.personal_notes || state.personalNotes || [];",
    "      // **A note the answer already says is not said again.**",
    "      //",
    "      // The answer carries the record's own note -- \"The exam page of",
    "      // your SIMS could not be read (nothing was found there).\" -- and",
    "      // the box under it said the same sentence again.  The student",
    "      // read one note twice under one answer, and a reply that repeats",
    "      // itself looks like a fault in the reply.",
    "      //",
    "      // The answer comes first and it is the better sentence, so the",
    "      // box keeps only the notes the answer does not carry.  A box with",
    "      // nothing left in it is not drawn.",
    "      notes = notes.filter(function (note) {",
    "        return !theNoteIsAlreadySaid(note, text);",
    "      });",
    "      if (notes.length) {",
    "        body.appendChild(elFrom(\"div\", \"notice notice-info\",",
    "          '<span class=\"notice-label\">Your connections</span>' +",
    "          notes.map(escapeHtml).join(\"<br>\")));",
    "      }",
)

ANCHOR_OLD = lines(
    "  function elFrom(tag, cls, html) {",
)

ANCHOR_NEW = HELPER + lines(
    "  function elFrom(tag, cls, html) {",
)


def splice(text: str, old: str, new: str, label: str) -> str:
    """Replace one block, or refuse the whole file."""

    if old not in text:
        raise SystemExit(f"the {label} is not in the file -- nothing was written")
    return text.replace(old, new, 1)


def main() -> int:
    source = APP.read_text(encoding="utf-8", newline="")

    if "theNoteIsAlreadySaid" in source:
        print("the page already keeps the note to one place")
        return 0

    patched = splice(source, ANCHOR_OLD, ANCHOR_NEW, "helper anchor")
    patched = splice(patched, NOTES_OLD, NOTES_NEW, "the notes block")

    APP.write_text(patched, encoding="utf-8", newline="")
    print("patched", APP)
    return 0


if __name__ == "__main__":
    sys.exit(main())
