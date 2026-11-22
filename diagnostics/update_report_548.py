"""Rewrite section 5.48: the lever that was measured and rejected.

The report is CRLF, so it is edited with a script that keeps the line
endings exactly as they are.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPORT = Path(__file__).resolve().parents[1] / "docs" / "BUILD_REPORT.md"

START = "## 5.48 Four passages instead of five"
END = "## 6. Reproducing this"

NEW = """## 5.48 The speed lever that cost evidence, and was thrown away

The prompt is the other half of the wait.  A question is made of three
things -- the passages the retriever found, the question itself, and
the instructions -- and only the first of them is ours to change.  The
measurement says what each passage costs:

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

That leaves the number of passages, and it is the one lever with a real
price.  Four passages was tried, measured over the whole benchmark,
and **rejected**:

| | five passages | four passages |
| --- | --- | --- |
| latency, median | 16.3 s | **11.6 s** |
| latency, mean | 17.3 s | **13.2 s** |
| the whole benchmark | 46.2 min | **35.1 min** |
| answered (of 120) | 109 | 108 |
| correctly refused (of 40) | 27 | 27 |
| retrieval hit rate | 0.958 | 0.958 |
| mean citation accuracy | 0.735 | 0.719 |
| mean keyword recall | 0.675 | 0.608 |
| citations per answer | 4.9 | **3.7** |

Over the benchmark, four passages looks harmless: the refusals, the
hit rate and the citation accuracy all hold.  **But the benchmark is an
average, and the question every student asks is not an average.**  The
browser check asks "What is the tuition fee for the BSc in CSE
programme?", and the fee table is a long one with a row per programme.
Asked that question eight times on the same machine:

| passages shown | gave the labelled per-credit figure | gave the total | seconds a question |
| --- | --- | --- | --- |
| five | **8 of 8** | 8 of 8 | 13.7 |
| four | **0 of 8** | 7 of 8 | 12.1 |

With four passages the model quoted **7,29,800** -- the *total* -- and
never once the per-credit figure with its label.  With five it quoted
the per-credit figure with its label every time.  The fifth passage is
the row that says which column is which, and a student told the total
when they asked the fee walks away with the wrong number.

That is the whole lesson of this section, and it is worth more than the
three and a half seconds: **the benchmark did not catch it.**  Its
figures barely moved -- one more refusal, one less answered question,
a citation accuracy inside the noise -- and the mean keyword recall
fell by 0.067, which the §5.22 band would have swallowed as sampling
noise.  The regression was only visible on the one question that
matters, and it was visible because the browser check asks a real
question and looks at the answer.

So the shipped configuration keeps **five** passages, and the speed
comes from the three things that cost the student nothing: the model is
not reloaded between questions, an answer is not allowed to run to the
token cap, and a loop is stopped while it is being written rather than
afterwards (§5.45).  The median question on the shipped system is
**16.3 s**, against 16.4 s before any of it -- and the question that
used to take 87 seconds now takes 59.

"""


def main() -> int:
    raw = REPORT.read_text(encoding="utf-8", newline="")
    newline = "\r\n" if "\r\n" in raw else "\n"

    start = raw.find(START.replace("\n", newline))
    end = raw.find(END.replace("\n", newline))
    if start < 0 or end < 0 or end < start:
        print("the section was not found")
        return 1

    raw = raw[:start] + NEW.replace("\n", newline) + raw[end:]
    REPORT.write_text(raw, encoding="utf-8", newline="")
    print("updated")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
