"""Does the answer come first, and does it come whole?

With the rule as it is worded, the model answers four times out of
five -- and once it gave the honest first half and stopped: "the
classroom does not describe the Assignment", and nothing about the
topics.  That is on topic and honest, and it is not an answer to "what
do I need to include".

So the order of the rule is measured too: whether the topics come
first and the caveat after, and whether the model is told not to stop
after the caveat.

    W3  the rule as it is worded now
    W4  the topics first, the caveat after
    W5  W4, and the model told not to stop at the caveat

    C:\\Python314\\python.exe diagnostics\\_which_order_makes_the_answer_whole.py
"""

from __future__ import annotations

import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

from campus_pu import llm_settings  # noqa: E402
from campus_pu.api.accounts import Accounts  # noqa: E402
from campus_pu.config import Settings  # noqa: E402
from campus_pu.llm import build_provider  # noqa: E402
from campus_pu.llm.prompts import (  # noqa: E402
    _SYSTEM_PROMPT_TEMPLATE,
    build_grounded_prompt,
    system_prompt_in,
)

STUDENT = "241000001@student.presidency.edu.bd"
QUESTION = (
    "What do I need to include in the Assignment on Pathao's Web "
    "Technologies for 263 CSE403.17 Internet and Web Technologies?"
)

ATTEMPTS = 8

#: The rule as it is worded now.
W3 = (
    "9. Some of the sources are the student's coursework: their "
    "assignments, their materials, and what their teachers posted in "
    "the course. A question about what an assignment asks for, or "
    "what to include in it, is answered from those. The teacher's "
    "posts say what the work is about: a post that lists the topics of "
    "a course's exam, or of an assignment, lists what the work on that "
    "topic is, and those topics ARE the answer to 'what do I need to "
    "include'. Give them. The assignment itself often carries no "
    "description in the classroom, and that is not a reason to refuse "
    "the question: say in one line that the classroom does not "
    "describe it, and then give what the teacher's post says about "
    "it. Answer this kind of question; do not decline it.\n"
)

#: The topics first, the caveat after.
W4 = (
    "9. Some of the sources are the student's coursework: their "
    "assignments, their materials, and what their teachers posted in "
    "the course. A question about what an assignment asks for, or "
    "what to include in it, is answered from those. The teacher's "
    "posts say what the work is about: a post that lists the topics of "
    "a course's exam, or of an assignment, lists what the work on that "
    "topic is, and those topics ARE the answer to 'what do I need to "
    "include'. Give those topics first. Then, in one line, say that the "
    "classroom does not describe the assignment itself, if it does not "
    "-- and that line never replaces the topics. Answer this kind of "
    "question; do not decline it.\n"
)

#: The same, and the model told not to stop at the caveat.
W5 = (
    "9. Some of the sources are the student's coursework: their "
    "assignments, their materials, and what their teachers posted in "
    "the course. A question about what an assignment asks for, or "
    "what to include in it, is answered from those. The teacher's "
    "posts say what the work is about: a post that lists the topics of "
    "a course's exam, or of an assignment, lists what the work on that "
    "topic is, and those topics ARE the answer to 'what do I need to "
    "include'. Give those topics first. Then, in one line, say that the "
    "classroom does not describe the assignment itself, if it does not "
    "-- and that line never replaces the topics, and never ends the "
    "answer. Answer this kind of question; do not decline it, and do not "
    "stop after the first sentence.\n"
)


def the_passages(settings) -> list[tuple[str, str]]:
    """The classroom passage, as the service would build it."""

    accounts = Accounts(settings, {})
    user = accounts.store.get_user_by_email(STUDENT)
    resolver = accounts.resolver(user)
    original = type(resolver)._live_record

    def kept(self, key):
        if key != "classroom":
            return original(self, key)
        return self._cached_record(key, max_age=None)

    type(resolver)._live_record = kept
    try:
        context = resolver.collect(QUESTION, [])
    finally:
        type(resolver)._live_record = original
    return [(source.label, source.text) for source in context.sources]


def main() -> int:
    settings = Settings.from_env()
    llm_settings.apply(settings)
    provider = build_provider(settings)
    sources = the_passages(settings)
    prompt = build_grounded_prompt(QUESTION, sources)

    for name, rule in (("W3 as it is worded now", W3), ("W4", W4), ("W5", W5)):
        system = system_prompt_in(
            "",
            _SYSTEM_PROMPT_TEMPLATE.format(
                refusal=(
                    "I could not find that in the Presidency University documents "
                    "I have."
                ),
                advice=(
                    " Then suggest which office the student should contact. Do "
                    "not guess. Do not estimate."
                ),
                extra=rule,
            ),
        )
        whole = 0
        partial = 0
        declined = 0
        print("=" * 72)
        print("##", name)
        print("=" * 72)
        for attempt in range(ATTEMPTS):
            result = provider.generate(
                prompt, system=system, temperature=0.2, max_tokens=1200
            )
            text = (result.text or "").strip()
            if not getattr(result, "ok", False):
                declined += 1
                print(f"  attempt {attempt + 1}: the call failed -- {result.error}")
                continue
            lowered = text.lower()
            if "could not find" in lowered:
                declined += 1
                print(f"  attempt {attempt + 1}: declined")
            elif "monolith" in lowered or "redis" in lowered:
                whole += 1
                print(f"  attempt {attempt + 1}: the whole answer")
            else:
                partial += 1
                print(f"  attempt {attempt + 1}: half an answer -- {text[:150]}")
        print()
        print(f"{name}: whole {whole}, half {partial}, declined {declined}")
        print()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
