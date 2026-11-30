"""The working notes, updated for this session's work.

`AGENTS.md` is the file the next person (or the next agent) reads before
changing anything, so it has to carry the decisions that were *made*,
not the decisions that were obvious.  This session made five:

  * the sign-in gate lives in the page, and `/chat` stays public;
  * what PUPA can answer is one catalogue on the server;
  * nothing above the chat box is a white card;
  * a cached copy and an attached account are different things;
  * the files that arrive on a phone are memory -- read, saved, answerable.

And one technical fact worth keeping: `campus_pu.knowledge` has to be
importable before `campus_pu.corpus.pipeline`, or the two import each
other in a circle.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent


def patch(name: str, old: str, new: str, marker: str) -> bool:
    path = ROOT / name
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


AGENTS_TESTS_OLD = "python run_tests.py            # 304 tests"

AGENTS_TESTS_NEW = "python run_tests.py            # 1067 tests"

AGENTS_INTERFACE_OLD = """* **A fallback must be visible.** `/health` reports which backend will
  answer, and the page says "fallback mode" when the extractive
  provider is standing in for the model. A graceful fallback that is not
  visible is a silent change of product.
"""

AGENTS_INTERFACE_NEW = """* **A fallback must be visible.** `/health` reports which backend will
  answer, and the page says "fallback mode" when the extractive
  provider is standing in for the model. A graceful fallback that is not
  visible is a silent change of product.

Five more rules came out of the work on the interface:

* **The sign-in gate lives in the page.** The composer and the command row
  are hidden until there is an account, and the sign-in card stands where
  they would be. The HTTP `/chat` endpoint stays public, because the
  corpus is public: the gate is about *your* record, not about the
  university's documents.
* **One catalogue, in one place.** What PUPA can answer is
  `campus_pu/capabilities.py`, served by `GET /api/pupa/capabilities`.
  The welcome screen, her bubble and the commands all read it, so they
  cannot disagree about what she can do.
* **Nothing above the chat box is a white card.** A white rectangle with a
  border and a shadow, floating over a white page, reads as a block that
  was dropped there by accident -- and the student said so, twice. PUPA's
  speech is words with a soft shadow under them; the command row is a line
  of tinted pills; the live suggestion is a line of underlined words.
* **A cached copy and an attached account are different things.** Removing
  the copies removes what is on this machine; detaching the account stops
  it coming back. The panel says which is which, and never conflates them.
* **The files that arrive on a phone are memory.** A file that arrives --
  through the linked phone or through Meta's webhook -- is read with the
  corpus's own readers, so a picture is read by OCR, and is saved into
  the corpus as the student's own material under the file's own name. It
  is then answerable from and citable by name. The same file is not read
  twice; a file whose size changed is read again, because a changed size
  is a changed file. A file that cannot be read keeps its reason and is
  tried again later -- it is not forgotten.
"""

AGENTS_INVARIANT_OLD = """106. **Today is the student's day, not Greenwich's.** The machine is the
    student's own and its clock is their clock, so "today" means their
    today. Between midnight and six in the morning the two are
    different days, and a student told that nothing is due today when
    it is due in four hours has been told something untrue.
"""

AGENTS_INVARIANT_NEW = """106. **Today is the student's day, not Greenwich's.** The machine is the
    student's own and its clock is their clock, so "today" means their
    today. Between midnight and six in the morning the two are
    different days, and a student told that nothing is due today when
    it is due in four hours has been told something untrue.
107. **`campus_pu.knowledge` must be importable on its own.**
    `corpus/pipeline.py` needs `MANUAL_DIRNAME` from `knowledge`, and
    `knowledge` needs the pipeline -- so the name is imported *late*, at
    the point of use. Moving that import back to the top of the file
    makes `import campus_pu.knowledge` fail with a half-initialised
    module, and the failure looks like a missing file rather than a
    circle.
108. **A file on a phone is read by the corpus's own readers.** Not by a
    second implementation. A PDF is a PDF, a spreadsheet is a spreadsheet
    and a photograph is a photograph that needs OCR, and the three of them
    are already read that way for the documents the student uploads. A
    second reader for the phone's files would drift from the first one
    and be wrong in a way nobody would notice.
"""


def main() -> int:
    made = 0
    made += patch("AGENTS.md", AGENTS_TESTS_OLD, AGENTS_TESTS_NEW, "agents-test-count")
    made += patch("AGENTS.md", AGENTS_INTERFACE_OLD, AGENTS_INTERFACE_NEW, "agents-interface-rules")
    made += patch("AGENTS.md", AGENTS_INVARIANT_OLD, AGENTS_INVARIANT_NEW, "agents-invariants-107")
    print("patches made:", made)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
