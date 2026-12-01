"""Is Gemini answering at all, and how long does it take?

The student's free allowance is nearly spent, and the new path asks the
model a second time (and, when that declines too, a third time to say
which passage answers the question).  So it has to be known whether the
model is answering, and how long a call takes -- a slow model turns
one question into three minutes of waiting.

The key is read from the install the way the service reads it and is
never printed.
"""

from __future__ import annotations

import pathlib
import sys
import time

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

PROMPT = (
    "These are passages from one student's own university record.\n\n"
    "[P1] Your Google Classroom\nCSE437 Final Exam Syllabus and Suggestions: "
    "Total 5 Questions. Answer any 4. Syllabus: Lecture Slides Week3, Week6 and Week7.\n\n"
    "[P2] What your record could not say\nThe exam page of your SIMS could not be "
    "read (nothing was found there).\n\n"
    "The student's question: what is my exam syllabus\n\n"
    "Which passage above answers the question? Answer with that passage's label "
    "and nothing else -- for example 'P3'. A passage that says what the record "
    "does **not** hold is not the answer. If none of them answers the question, "
    "answer 'none'."
)


def main() -> int:
    from campus_pu.config import Settings
    from campus_pu import llm_settings
    from campus_pu.llm.http_providers import GeminiProvider

    # The accounts live in one place on the machine now, and the running
    # service reads that place -- so the session is started **there**, or
    # the service is asked as a stranger.
    settings = Settings.from_env()
    key = llm_settings.saved_key(settings)
    print("a key is saved here:", bool(key))
    if not key:
        print("no key -- the answers cannot be the model's")
        return 1

    provider = GeminiProvider(model=settings.llm_model, api_key=key)
    for attempt in range(3):
        started = time.perf_counter()
        result = provider.generate(
            PROMPT,
            system=(
                "You match a question to the passage that answers it. "
                "You answer with a label and nothing else."
            ),
            temperature=0.0,
            max_tokens=40,
        )
        took = time.perf_counter() - started
        text = str(getattr(result, "text", "") or "")
        print(
            f"call {attempt + 1}: {took:.1f}s ok={getattr(result, 'ok', False)} "
            f"model={getattr(result, 'model', '')} error={str(getattr(result, 'error', ''))[:120]}"
        )
        print("   said:", text[:120].replace("\n", " "))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
