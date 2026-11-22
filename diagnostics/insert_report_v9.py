"""Insert the two new build-report sections.

The report is CRLF, so it is edited with a script that keeps the line
endings exactly as they are, rather than by writing the file out from a
string that has LF in it.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPORT = Path(__file__).resolve().parents[1] / "docs" / "BUILD_REPORT.md"

MARKER = "## 6. Reproducing this"

SECTION_SPEED = """## 5.45 The reply was too late, and the reason was not the one I assumed

The student said the reply was too slow. The first assumption was the
obvious one: Ollama unloads a model a few minutes after the last
question, so every question was paying to load it again. That was
true, and it was fixed -- every request now carries `keep_alive`, so
the model stays resident between questions. Measured on a warm cache,
a question's wall clock fell from about **14.5 s to about 8.5 s**,
because the loading time was simply gone.

Then the reply was still late, so the breakdown was measured instead of
guessed (`diagnostics/probe_latency.py`, `diagnostics/breakdown.py`):

| part of a question | share |
|---|---|
| retrieval, embedding, the refusal gate | about 3% |
| the model *reading* the prompt (prefill) | about 38-40% |
| the model *writing* the answer (generation) | about 60% |

The generation rate is the floor. On this machine -- an i5-1135G7,
four cores, no GPU -- `gemma3:1b` writes about **fifteen tokens a
second**, and a grounded answer averages eighty-seven tokens. Nothing
in the code changes that number. So the levers are not "make the model
faster"; they are "stop asking it for more than it needs".

**The token cap was the tail.** One question in ten ran all the way to
the old 900-token cap: forty-seven seconds of generation for an answer
that was padding. The cap is now **400**, which is above the measured
average of 87 and below the padding. The answers do not change -- they
were never that long.

**A loop is stopped while it is being produced.** `cut_repetition` used
to cut a degenerate loop out of an answer *after* the model had spent
the time writing it. The streaming path now asks the same question
before it acts: `has_degenerate_repetition` applies the same rule --
a sentence more than twice, or a cycle of one to three sentences gone
round twice -- and the generation stops the moment it fires. The two
use the same limit and the same patterns, so the answer that arrives is
the answer the cut would have produced; it just arrives sooner.
`tests/test_speed.py` asserts exactly that, by comparing the two.

**The context window was measured and it does not matter.** Ollama
reserves a key/value cache for the model's whole context, so a smaller
`num_ctx` *looked* like it should help. It does not: across
`num_ctx` of 2048, 4096 and 8192, the mean first prefill was 12.0 s,
11.9 s and 13.5 s -- inside the run-to-run noise of a shared machine.
It is not shipped as a speed lever because it is not one.

**And one measurement explains a number that would otherwise look
wrong.** The same prompt sent twice costs 80 milliseconds of prefill
the second time, against 13 seconds the first time: Ollama keeps the
key/value state of the last prompt, so a repeated prompt is nearly
free. That is not something to ship -- a student asks different
questions -- but it means a benchmark of near-identical questions is
faster than a student asking varied ones, and it means the *first*
question after a pause is the slow one. `keep_alive` is what fixes
that case, and it is why it is in every request.

What did not change: the answer. The prompt is the same, the corpus is
the same, and the refusal gate is the same. The v9 evaluation on the
same corpus is the evidence for that, and §4.1 carries both runs.

## 5.46 The "teach it" panel took text, which is not what a student has

The panel asked for material to be pasted into a box. That is fine and
it is not what most of the material is. A student has the course
outline as a **PDF**, the fee table as a **spreadsheet**, and the
notice on the laboratory door as a **photograph**.

The loaders already read PDF, Word, CSV, Markdown, text and HTML. Two
doors were missing:

**A spreadsheet.** `.xlsx` and `.xlsm` are read with `openpyxl`, one
block per row, with the sheet name as the section heading -- so a table
is read *as a table*, with its labels beside its numbers, which is the
same rule the university website's tables already follow (§5.30).

**A picture.** This one needed a decision, and the decision is the
whole point of the section. A picture has no text in it, so there is
nothing to cite. What gets indexed is **what was read out of it**:
`campus_pu/vision.py` sends the picture to `moondream`, a small model
that can see, and writes the reading into a document beside it. That
document is what the assistant cites; the picture is kept for the
record. The knowledge list therefore skips the picture -- offering it
as a document would show the student two entries for one document, one
of which the assistant can never reach.

If the picture cannot be read -- no vision model installed, an image the
model will not describe -- the door says so, and says what would fix
it. It does not offer an empty document as though it had worked.

**A refusal has to name the file.** `.xls` is the old binary Excel
format: a different format entirely, needing a library that is not
installed. It is refused with the way out -- "save it as `.xlsx`" --
because a student who is only told "unsupported format" will try the
upload again. Every other unreadable format is refused with the list
of what *is* read. And a refused upload leaves nothing behind: the
check is made before the file is copied, so there is no half-added
document to puzzle over later.

**A door that saves must also rebuild.** The command-line `add` is
followed by a rebuild; an upload made in a browser is not, so
`add_upload` schedules one. The rebuild runs in the background and
the panel says so, because a student who teaches the assistant
something and immediately asks about it must not be told the corpus
does not know.

**The dependency is optional on purpose.** `python-multipart` is what
makes a browser upload possible, and it is not part of a standard
install. The import of `UploadFile` is guarded, so a machine without
it still starts the assistant and simply does not offer the door --
rather than failing to start at all, which would take the whole system
down over one missing package. `openpyxl` is in the same position: the
spreadsheet reader needs it, and without it the spreadsheet formats are
refused by name like any other unreadable format.

"""

BODY = SECTION_SPEED


def main() -> int:
    raw = REPORT.read_text(encoding="utf-8", newline="")
    if "## 5.45" in raw:
        print("already inserted")
        return 0
    if MARKER not in raw:
        print("marker not found")
        return 1

    newline = "\r\n" if "\r\n" in raw else "\n"
    body = BODY.replace("\n", newline)
    marker = MARKER.replace("\n", newline)
    raw = raw.replace(marker, body + marker)
    REPORT.write_text(raw, encoding="utf-8", newline="")
    print("inserted")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
