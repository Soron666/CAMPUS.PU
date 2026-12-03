"""Teach the reader the words Classroom writes about a piece of work.

The Classwork list writes the state of the work on a chip beside it:
"Completed Assignment" for work the student has handed in, "Assignment"
for work they have not.  The reader looked for words in the row's own
text and knew neither of those, so the state came out **empty** -- and
an empty state was read as "not turned in", which told the student they
had not handed in work they had.

The chip is read now, first, and the words Classroom writes are known:

* "not turned in" holds "turned in" inside it, and "turned in late"
  holds it too, so the longer phrase has to be found first;
* "completed" is what the Classwork list writes for work that was
  handed in;
* a single word has to be a whole word: "template" holds "late" inside
  it, and a piece of work is not late because its title mentions a
  template.

The chip is found by the class name Google gives it, and also by what
it says, so a change in the class name does not silently take the state
away again.

This patch is atomic per file: if any ``old`` string is missing, the
file is not written.

Usage:
    python diagnostics/_patch_the_reader_knows_the_words.py
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
PAGES = ROOT / "campus_pu" / "integrations" / "google_pages.py"

NL = "\r\n"


def lines(*parts: str) -> str:
    """The parts as one CRLF block."""

    return NL.join(parts)


STATES_OLD = lines(
    "#: What the student has done with a piece of coursework.",
    "_WORK_STATES = (",
    '    "turned in",',
    '    "not turned in",',
    '    "missing",',
    '    "graded",',
    '    "late",',
    '    "returned",',
    '    "resubmitted",',
    '    "draft",',
    '    "excused",',
    ")",
)

STATES_NEW = lines(
    "#: What the student has done with a piece of coursework.",
    "#:",
    "#: The order matters, and it is the order of the phrases rather than",
    "#: the order of the alphabet: \"not turned in\" holds \"turned in\"",
    "#: inside it, and \"turned in late\" holds it too.  The longer phrase",
    "#: has to be found first, or a work that was never handed in is read",
    "#: as a work that was.",
    "#:",
    "#: \"completed\" is in the list because that is what the Classwork list",
    "#: writes for work the student has handed in: the chip beside a piece",
    "#: of work reads \"Completed Assignment\".",
    "_WORK_STATES = (",
    '    "not turned in",',
    '    "turned in late",',
    '    "turned in",',
    '    "completed",',
    '    "missing",',
    '    "graded",',
    '    "late",',
    '    "returned",',
    '    "resubmitted",',
    '    "draft",',
    '    "excused",',
    ")",
    "",
    "#: The kinds of piece of work.  The chip says \"<state> <kind>\" when",
    "#: the student has done something with the work, and only the kind",
    "#: when they have not.",
    '_WORK_KINDS = ("assignment", "question", "material")',
)

PUSH_OLD = lines(
    "        out.push({",
    "            id: node.getAttribute('data-stream-item-id') || '',",
    "            kind: node.getAttribute('data-stream-item-type') || '',",
    "            text: (node.innerText || '').replace(/\\s+/g, ' ').trim(),",
    "            blocks: blocks,",
    "            pieces: pieces",
    "        });",
)

PUSH_NEW = lines(
    "        // The chip beside the work is where Classroom says what the",
    "        // student has done with it: \"Completed Assignment\" for work",
    "        // that was handed in, \"Assignment\" for work that was not.",
    "        // The row's own text holds the chip as well, but it also",
    "        // holds the title and the date, and those are read for other",
    "        // things.",
    "        var chip = '';",
    "        var chipNode = node.querySelector('.PazDv');",
    "        if (chipNode) {",
    "            chip = (chipNode.innerText || '').replace(/\\s+/g, ' ').trim();",
    "        }",
    "        if (!chip) {",
    "            // The class name Google gives the chip may change, so the",
    "            // chip is found by what it says as well: a short text that",
    "            // is a state on its own, or a state followed by the kind",
    "            // of the work.",
    "            var phrases = __STATES__;",
    "            var kinds = __KINDS__;",
    "            var shorts = node.querySelectorAll('div, span, a');",
    "            for (var c = 0; c < shorts.length && !chip; c++) {",
    "                var piece = (shorts[c].innerText || '')",
    "                    .replace(/\\s+/g, ' ').trim();",
    "                if (!piece || piece.length > 40) continue;",
    "                var low = piece.toLowerCase();",
    "                var ok = false;",
    "                for (var p = 0; p < phrases.length && !ok; p++) {",
    "                    if (low === phrases[p]) { ok = true; break; }",
    "                    for (var k = 0; k < kinds.length; k++) {",
    "                        if (low === phrases[p] + ' ' + kinds[k]) {",
    "                            ok = true;",
    "                            break;",
    "                        }",
    "                    }",
    "                }",
    "                if (ok) chip = piece;",
    "            }",
    "        }",
    "        out.push({",
    "            id: node.getAttribute('data-stream-item-id') || '',",
    "            kind: node.getAttribute('data-stream-item-type') || '',",
    "            chip: chip,",
    "            text: (node.innerText || '').replace(/\\s+/g, ' ').trim(),",
    "            blocks: blocks,",
    "            pieces: pieces",
    "        });",
)

JS_TAIL_OLD = lines(
    "    return out;",
    '}"""',
    "",
    "",
    "def _course_entries(browser: _Browser) -> list[dict[str, Any]]:",
)

JS_TAIL_NEW = lines(
    "    return out;",
    '}"""',
    "",
    "#: The states and the kinds are put into the page's own script, so that",
    "#: the chip can be found by what it says and not only by the class name",
    "#: Google happens to give it today.",
    '_WORK_JS = _WORK_JS.replace("__STATES__", json.dumps(list(_WORK_STATES)))',
    '_WORK_JS = _WORK_JS.replace("__KINDS__", json.dumps(list(_WORK_KINDS)))',
    "",
    "",
    "def _course_entries(browser: _Browser) -> list[dict[str, Any]]:",
)

STATE_OLD = lines(
    "def _work_state(text: str, pieces: list[str]) -> str:",
    '    """What the student has done with it."""',
    "",
    "    for source in (text,) + tuple(pieces):",
    "        lowered = source.lower()",
    "        for word in _WORK_STATES:",
    "            if word in lowered:",
    "                return word",
    '    return ""',
)

STATE_NEW = lines(
    "def _state_in(text: str) -> str:",
    '    """The state word in this text, when there is one.',
    "",
    "    A phrase is looked for as it is written, and a single word has to",
    "    be a whole word: \"template\" holds \"late\" inside it, and a piece",
    "    of work is not late because its title mentions a template.",
    '    """',
    "",
    '    lowered = (text or "").lower()',
    "    for word in _WORK_STATES:",
    '        if " " in word:',
    "            if word in lowered:",
    "                return word",
    "            continue",
    "        if re.search(rf\"\\b{re.escape(word)}\\b\", lowered):",
    "            return word",
    '    return ""',
    "",
    "",
    "def _work_state(chip: str, text: str, pieces: list[str]) -> str:",
    '    """What the student has done with it.',
    "",
    "    The chip beside the work is where Classroom says it, so it is read",
    "    first: it reads \"Completed Assignment\" for work the student has",
    "    handed in, and \"Assignment\" for work they have not.  The rest of",
    "    the row is read afterwards, because the older Classroom wrote the",
    "    state in the row's own words.",
    '    """',
    "",
    "    for source in (chip, text) + tuple(pieces):",
    "        state = _state_in(source)",
    "        if state:",
    "            return state",
    '    return ""',
)

CALL_OLD = "    state = _work_state(text, pieces)"
CALL_NEW = '    state = _work_state(str(item.get("chip", "")), text, pieces)'


def splice(text: str, old: str, new: str, label: str) -> str:
    """Replace one block, or refuse the whole file."""

    if old not in text:
        raise SystemExit(f"the {label} is not in the file -- nothing was written")
    return text.replace(old, new, 1)


def main() -> int:
    source = PAGES.read_text(encoding="utf-8", newline="")

    if "_WORK_KINDS" in source:
        print("the reader already knows the words")
        return 0

    patched = splice(source, STATES_OLD, STATES_NEW, "the list of states")
    patched = splice(patched, PUSH_OLD, PUSH_NEW, "the chip in the page's script")
    patched = splice(patched, JS_TAIL_OLD, JS_TAIL_NEW, "the end of the page's script")
    patched = splice(patched, STATE_OLD, STATE_NEW, "the state reader")
    patched = splice(patched, CALL_OLD, CALL_NEW, "the call to the state reader")

    PAGES.write_text(patched, encoding="utf-8", newline="")
    print("patched", PAGES)
    return 0


if __name__ == "__main__":
    sys.exit(main())
