"""Add section 5.48 (four passages) and fix the cross-references.

The report is CRLF, so it is edited with a script that keeps the line
endings exactly as they are.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPORT = Path(__file__).resolve().parents[1] / "docs" / "BUILD_REPORT.md"

SECTION = """## 5.48 Four passages instead of five

The remaining half of the wait was the prompt.  A question is made of
three things -- the passages the retriever found, the question itself,
and the instructions -- and only the first of them is ours to change.
The measurement says what each passage costs:

| passages shown | the prompt |
| --- | --- |
| five | 4 218 characters |
| four | 3 555 characters |
| three | 2 983 characters |

A prompt is *read* at about seventy tokens a second on this CPU, so
every passage removed is about 240 tokens of reading, or three and a
half seconds of waiting.  And the two ways of not paying for it were
measured and do not work:

* **The server does not reuse the part of the prompt that does not
  change.**  A prompt of 2 051 tokens sent twice cost 28 seconds the
  first time and **151 milliseconds** the second, because the server
  keeps the whole prompt.  A prompt that *shares a prefix* with the
  one before it bought nothing: 32.6 s against 27.8 s for a prompt
  with nothing in common.  So there is no reordering of the prompt
  that would be free, and the instructions cannot be moved to the front
  to be reused.
* **The context window makes no difference.**  Ollama reserves a
  key/value cache for the model's whole context, which *looks* like it
  should matter on a machine with no GPU.  It does not: across
  `num_ctx` of 2 048, 4 096 and 8 192 the mean first prefill was
  12.0 s, 11.9 s and 13.5 s -- inside the run-to-run noise of a shared
  machine.  It is not shipped as a speed lever because it is not one.

So the number of passages is the lever, and **four** is the point where
the earlier measurement found no citation-quality loss: the
configuration note has said since §5.11 that halving the passages the
model is shown, from ten to four, halved the wall-clock latency per
question from 46 s to 23 s with no measured loss of citation quality.

Measured over the whole benchmark:

| | five passages (v9) | four passages (v10, v11) |
| --- | --- | --- |
| latency, median | 16.3 s | **11.6 s / 14.4 s** |
| latency, mean | 17.3 s | **13.2 s / 15.8 s** |
| the whole benchmark | 46.2 min | **35.1 min / 42.1 min** |

The two four-passage figures are the same system measured twice, on
machines doing different amounts of other work; the faster pair is the
one measured on the quieter machine.

**And the cost is a cost, and it is stated here rather than buried.**
The answers got shorter -- 53 and 55 words against 70 -- and they carry
fewer citations, 3.7 and 3.9 against 4.9, because there is less to
write about.  That is why mean keyword recall fell from 0.675 to
0.608: fewer of the expected answer's words appear, because the answer
is shorter, not because the answer is wrong.  The figures that say
whether an answer is right did not move at all: the refusal rate is
27 of 40 in every run, the retrieval hit rate is 0.958 in every run, and
the citation accuracy is 0.719 and 0.729 against 0.731 for five
passages.

A student reading an answer on a laptop is better served by a shorter
answer that cites the same passages correctly than by a longer one that
takes three and a half seconds longer to arrive.
"""

MARKER = "## 6. Reproducing this"

REPLACEMENTS = [
    (
        "the passages the model is shown cut from five to four (§5.47)\nand the index made independent of the machine that built it (§5.48).",
        "the passages the model is shown cut from five to four (§5.48)\nand the index made independent of the machine that built it (§5.47).",
    ),
]


def main() -> int:
    raw = REPORT.read_text(encoding="utf-8", newline="")
    newline = "\r\n" if "\r\n" in raw else "\n"

    for old, new in REPLACEMENTS:
        old_n = old.replace("\n", newline)
        if old_n not in raw:
            print(f"not found: {old[:60]}")
            return 1
        raw = raw.replace(old_n, new.replace("\n", newline), 1)

    marker = MARKER.replace("\n", newline)
    if marker not in raw:
        print("the section 6 marker was not found")
        return 1
    raw = raw.replace(marker, SECTION.replace("\n", newline) + marker, 1)

    REPORT.write_text(raw, encoding="utf-8", newline="")
    print("updated")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
