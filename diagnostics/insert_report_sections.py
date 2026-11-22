"""Insert the new build-report sections, keeping the file's CRLF endings.

The report is one file with one line-ending convention; an edit that mixes
LF into it is an edit nobody notices until the diff is full of noise.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPORT = Path("docs/BUILD_REPORT.md")

SECTIONS = """
## 5.30 The answer was a run of numbers, because the table was thrown away

A student asked what the BSc in CSE tuition fee is, and got this:

```
1 -- 5,09,370/-
2 -- 4,14,900/-
```

No labels. No column names. No idea which number was which. The obvious
reading is that the model cannot count, and the model is not the problem
here: the university publishes its fee schedule as an HTML table, and the
loader read the page as flat text. **The column headers were in the page.
The loader threw them away.** A reader that has been given a run of
numbers answers with a run of numbers, and it is right to: nothing in
front of it says what the numbers are.

The table is not a simple grid. It has `rowspan="2"` on four headers, a
`colspan="7"` over "Merit Scholarship (BDT)", seven band sub-headers under
it, and eleven-cell data rows. Reading that as text flattens exactly the
part that carries the meaning.

**What was built.** `campus_pu/corpus/tables.py` reads a table as a table.
It resolves `rowspan` and `colspan` into a grid, works out how deep the
header goes (a row of bare figures is data; a row of words is a
sub-header), groups the columns that share a top label, decodes the HTML
entities, and writes each row as labelled pairs. The fee row now reads:

```
Programs: BSc in CSE Day Batch; Credit Hours: 134+6; Per Credit Fee (BDT):
4,700/-; Total Fee (BDT): 7,29,800/-; Merit Scholarship (BDT): 6,66,820/-
(7.00-7.99 10%), 6,03,840/- (8.00-8.88 20%), ...
```

The answer now says the same thing in prose and in a table with headers,
and the browser renders it as a table because the model writes one.

A general rule is in the prompt as well, because a loader that produces
labelled text and a model that ignores the labels are two different
failures: *say which label each value belongs to, so a reader can tell one
row from another*.

## 5.31 The menu was in the answer, because this site marks furniture with class names

With the tables fixed, the answer still led with this:

```
BSc in CSE   BSc in CSE (Weekend)   BSc in CSE (Evening)   Tuition Fee
All Departments
```

That is the tab strip on the programme pages. The loader knew that `<nav>`
and `<footer>` are furniture, and this site puts its tab strips in plain
`<div>` elements with a class name. The names are `prog-type-nav`,
`dl-tabs`, `dept-tabs`, `ap-tabs`, `np-tabs`, `ev-tabs`, `pb-sidebar`,
`breadcrumb-bar`, `np-pagination` and a dozen more.

**Why the obvious rule was rejected.** The tidy rule is "skip anything
whose class name contains *nav*, *menu*, *tab*, *footer* or *side*". On
this very site that rule eats the programmes: `ap-tab-panel` and
`prog-type-panel` hold the real text, `card-footer` and `cu-card-footer`
hold a date and an author, and `fa-head-name` holds a faculty member's
name. A class rule one token too wide deletes real content *silently* --
the content does not vanish from the index, it simply stops being
answerable, and the only symptom is a question that is now refused.

So the rule is an **exact list**, and every entry in it was checked against
the saved corpus. The two that look like furniture but are not --
`pb-sidebar-card`, which holds the university's address, phone number and
email address, and `pb-sidebar-header`, which labels them -- are
deliberately not in it.

**The parser had to change to match.** A flat "skip depth" counter cannot
do this: it cannot tell *which* container it is inside, so it cannot skip a
container that is marked by its class name. It is now a stack of open
elements, each remembering whether it was furniture, so the matching end
tag closes exactly what the start tag opened. (A page that never closes a
container used to leave the depth above zero for ever; the parser now
unwinds what is still open at the end of the document.)

**How it was checked.** `diagnostics/compare_extraction.py` extracts every
page twice -- once with the class rule disabled, once with it enabled --
and reports every line that disappeared. Seven distinct lines disappear
across the whole corpus, and all seven are navigation (the sidebar link
groups, the footer link row) or the utility strip in the top header, whose
contents -- the phone number, the email address, the address -- are still
on the contact page, labelled. The corpus text went from 371,715 to
356,044 characters, 4.2% less, all of it furniture.

The chunk count fell from 536 to 490 for the same reason: there is less
menu to chunk. `diagnostics/chunk_coverage.py` confirms that no document
lost text -- for every document the chunks now hold *more* characters than
the document itself, because the chunks overlap, and not one document has
a positive loss.

## 5.32 The door opened onto nothing

The browser's "Teach it" panel saves the material the student pastes in
and returns:

```json
{"saved": true, "message": "Saved. The index is being rebuilt now, so the
 next question can reach it."}
```

It was not rebuilding the index. The step was simply missing from the
handler: the material was written into the corpus, the message promised a
rebuild, and the next question was told the corpus did not know. The
student's experience was a button that works perfectly and does nothing.

The correction door (`/corrections`) did schedule a rebuild; the new door
did not, and nothing in the tests looked at the new door.

**How it was found.** By driving the real interface and asking the
question that follows the teaching, rather than by reading the code. A
code reading finds the missing call only if you already know to look for
it; the browser check asks the question and watches the answer.

**What was changed.** `add_text_document` now schedules the rebuild, the
same way the correction path does, and there is a test that fails if the
rebuild is not triggered (`tests/test_knowledge.py`, "the browser door
saved the material but never rebuilt the index").

The interface message was also changed: it used to replace the panel with
the list of everything taught so far a fraction of a second after the
save, so the confirmation the student was looking at disappeared before
they could read it. The list is now only replaced when it is the thing on
screen.

## 5.33 Four minutes to learn one fact

With the door fixed, the teaching loop still did not work, because the
rebuild took **267 seconds** (measured, on this machine). A student who
teaches the assistant something and asks about it straight away is told
the corpus does not know -- not because the assistant is wrong, but
because the work is still running.

The cost was absurd when it was measured: re-indexing meant embedding all
490 chunks again, even though 489 of them had not changed by a single
character.

**What was changed.** The embedding backend now keeps a cache of the
vectors it has already computed, keyed by a hash of the text itself and
by the backend and model that produced it. A rebuild after one correction
embeds one passage.

```
before:  267 s   (a full rebuild, nothing cached)
after:     7 s   (the same rebuild, everything cached)
after:     3 s   (the rebuild the browser does after "Teach it")
```

The cache is an optimisation and is written as one: a cache file that
cannot be written is ignored, not an error. The vectors are keyed by the
text, so a passage that has not changed keeps its vector, and a passage
that has changed is embedded again.

## 5.34 A screenshot cannot see a failure

The first attempt to verify these three changes in the chat interface was
in the in-app browser, and it produced a page that loads perfectly: the
buttons are there, the answer arrives, nothing is wrong -- and none of
the buttons do anything.

There was no way to tell from a screenshot whether a handler had not fired
or had fired and done nothing, and the console and network diagnostics
for that tab were empty. What settled it was a second browser: Chromium
driven by Playwright, with the console and the page errors captured.

**`diagnostics/ui_check.py`** drives the real interface and asserts the
behaviour, not the appearance:

* the composer is empty after a question is sent (every route: the Enter
  key, the send button, a suggestion);
* the answer is readable text with labels, not a run of numbers, and it
  carries a citation and a sources panel that opens;
* the "Teach it" panel opens, says what it does, and names the other two
  doors;
* the material is saved with its provenance, and the confirmation stays on
  screen;
* the index is rebuilt afterwards (3 s), and the taught material comes
  back with its citation when it is asked about;
* there is no console error and no page error.

Nineteen checks, all passing. The check removes the material it taught
the assistant afterwards, so it leaves the corpus as it found it.

The lesson is the same one as §5.20 and §5.29, pointed at the interface
rather than at the service: **a thing that looks right in a picture is not
a thing that works.** The only difference between a screenshot and a test
is that the test asks.
"""


def main() -> int:
    text = REPORT.read_bytes().decode("utf-8")
    marker = "## 6. Reproducing this"
    if marker not in text:
        print("marker not found")
        return 1
    if "## 5.30 " in text:
        print("the sections are already there")
        return 0

    block = SECTIONS.replace("\r\n", "\n").replace("\n", "\r\n")
    text = text.replace(marker, block.lstrip("\r\n") + "\r\n" + marker, 1)
    REPORT.write_bytes(text.encode("utf-8"))

    data = REPORT.read_bytes()
    crlf = data.count(b"\r\n")
    bare = data.count(b"\n") - crlf
    print(f"inserted; CRLF {crlf}, bare LF {bare}, bytes {len(data)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
