"""A question that points at the answer before it is written out in full.

The student asked "when is next semester starting", was told "Spring
2027", and then asked "when?" -- and PUPA answered with the refusal that
says the question is outside what she is here for, because "when?" names
nothing of the university and nothing of the record.

But "when?" is not a question about the weather.  It is a question about
the answer that came before it, and the answer to it is the answer to
the question before it.

So the model is asked to write the full question -- "When does the next
semester start?" -- and that is the question that is asked.  The student
still sees the two words they wrote: the tailoring is behind the
answer, and the text on the screen is theirs.

And when there is no model, the question before it is asked again, which
is the old answer and the right one.

Usage:
    python diagnostics/_patch_the_follow_up_is_written_out.py
"""

from __future__ import annotations

import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = pathlib.Path(__file__).resolve().parents[1]


def splice(path: pathlib.Path, old: str, new: str, marker: str) -> None:
    """Put ``new`` in place of ``old``, keeping the file's own line endings."""

    raw = path.read_bytes()
    eol = b"\r\n" if b"\r\n" in raw else b"\n"
    old_bytes = old.replace("\n", eol.decode()).encode("utf-8")
    new_bytes = new.replace("\n", eol.decode()).encode("utf-8")
    if old_bytes not in raw:
        if new_bytes in raw:
            print(f"  already done: {path.name} ({marker})")
            return
        raise SystemExit(f"the text to replace is not in {path.name} ({marker})")
    if raw.count(old_bytes) > 1:
        raise SystemExit(f"the text to replace is not unique in {path.name} ({marker})")
    path.write_bytes(raw.replace(old_bytes, new_bytes, 1))
    print(f"  patched: {path.name} ({marker})")


def main() -> int:
    scope = ROOT / "campus_pu" / "scope.py"
    tailor = ROOT / "campus_pu" / "tailor.py"
    app = ROOT / "campus_pu" / "api" / "app.py"

    # -- a follow-up is a question about the answer before it ----------------
    splice(
        scope,
        '''def is_a_pushback(question: str) -> bool:''',
        '''#: The words that open a question which is about the answer that came
#: before it: "when?", "why?", "how much?".
_FOLLOW_UP_WORDS = (
    "when",
    "why",
    "how",
    "what",
    "who",
    "where",
    "which",
    "and",
    "then",
    "more",
    "ok",
    "okay",
)

#: A follow-up is short.  A long question names its own subject.
_FOLLOW_UP_MAXIMUM = 24


def is_a_follow_up(question: str) -> bool:
    """Is this a question about the answer that came before it?

    "When?" and "why?" cannot be answered by anybody on their own: they
    point at the answer before them.  A question that names its own
    subject -- a course, a semester, "my" -- is not a follow-up, and it
    is answered as it is written.
    """

    text = re.sub(r"\\s+", " ", (question or "").strip().lower())
    text = text.strip(" .?!")
    if not text or len(text) > _FOLLOW_UP_MAXIMUM:
        return False
    if text.split(" ")[0] not in _FOLLOW_UP_WORDS:
        return False
    if mentions_university(question) or mentions_record(question):
        return False
    if COURSE_CODE_RE.search(question or ""):
        return False
    return True


def is_a_pushback(question: str) -> bool:''',
        "a follow-up is recognised",
    )

    # -- and the model writes the question out ------------------------------
    splice(
        tailor,
        '''def _chip(offer: Offer) -> dict[str, str]:''',
        '''#: The words the model is given when the student asks a question that
#: points at the answer before it.
FOLLOW_UP_SYSTEM = """You write the full question a student meant.

The student asked something, was given an answer, and then asked a short question that points at that answer.  Your job is to write the question they actually meant, as a complete question that somebody could answer without reading the conversation.

Rules:
1. The question must be about the same subject as the question before it, unless the student's own words are plainly about something else.
2. Write it the way the student would have written it if they had been thinking clearly.
3. Write one question, and nothing else.  No explanation, no quotation marks, no list.
4. If the student's own words already are a complete question, write them out as they are, with the subject of the previous question filled in."""

FOLLOW_UP_PROMPT = """The student asked before:
{previous}

The answer they were given began:
{answer}

Now the student asks:
{line}

Write the full question they meant."""


def the_full_question(model: Any, line: str, previous: str, answer: str = "") -> str:
    """The question the student meant, written out in full.

    "When?" on its own cannot be answered by anybody: it is a question
    about the answer that came before it.  So the model is asked to write
    the full question, and that is the question that is asked.  The
    student still sees the words they wrote.

    Nothing at all is the honest answer when there is no model or when
    the model's answer cannot be read; the caller asks the question
    before it instead.
    """

    if model is None:
        return ""
    try:
        model.timeout = TIMEOUT_SECONDS
        result = model.generate(
            FOLLOW_UP_PROMPT.format(
                previous=previous,
                answer=(answer or "")[:300],
                line=line,
            ),
            system=FOLLOW_UP_SYSTEM,
            temperature=0.0,
            max_tokens=120,
        )
    except Exception:  # noqa: BLE001 - the old answer is a good enough answer
        return ""
    if not getattr(result, "ok", False):
        return ""

    asked = " ".join(str(getattr(result, "text", "") or "").split()).strip()
    asked = asked.strip('"').strip("'").strip()
    if len(asked) < 8 or not asked.endswith("?"):
        return ""
    return asked


def _chip(offer: Offer) -> dict[str, str]:''',
        "the model writes the question out",
    )

    # -- and the chat asks the question that was written -------------------
    splice(
        app,
        '''        pushback = False
        if conversation.turns:
            last = conversation.turns[-1]
            previous = last.question''',
        '''        pushback = False
        # The question before this one, and the answer it was given.  A
        # question that points at that answer -- "when?" -- is answered
        # in the light of it.
        previous = ""
        last = None
        if conversation.turns:
            last = conversation.turns[-1]
            previous = last.question''',
        "the question before is kept",
    )

    splice(
        app,
        '''            # The personal evidence is collected here, inside the
            # generator, so the response starts immediately and the
            # student sees the sources before the answer is written.
            personal = _personal_context(
                request, spoken, [turn.question for turn in conversation.turns]
            )
            for event in assistant.ask_stream(
                spoken,''',
        '''            # A question that points at the answer before it -- "when?",
            # "why?" -- cannot be answered by anybody on its own.  The
            # model is asked to write the full question, and that is the
            # question that is asked.  The student still sees the words
            # they wrote: the tailoring is behind the answer.
            #
            # And when there is no model, the question before it is asked
            # again, which is the old answer and the right one.
            working = spoken
            if previous and scope.is_a_follow_up(question):
                from .. import tailor

                written = tailor.the_full_question(
                    tailor.the_model(settings),
                    question,
                    previous,
                    str(last.answer or "") if last is not None else "",
                )
                working = written or previous

            # The personal evidence is collected here, inside the
            # generator, so the response starts immediately and the
            # student sees the sources before the answer is written.
            personal = _personal_context(
                request, working, [turn.question for turn in conversation.turns]
            )
            for event in assistant.ask_stream(
                working,''',
        "the chat asks the question that was written",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
