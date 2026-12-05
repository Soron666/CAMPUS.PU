"""Which wording of the coursework rule makes the model answer?

The rule is in the prompt as one sentence, and with it the model
answers the Pathao question five times out of eight and declines three
times -- and a decline shows the student the classroom passage quoted
out.  A third of the time is not good enough.

So the wordings are measured, eight questions each, and the one that
declines least is the one that goes in.

Run it with the live virtual environment:

    "C:\\Users\\Rasel-HR\\Desktop\\CAMPUS.PU (7)\\CAMPUS.PU\\.venv\\Scripts\\python.exe" ^
        diagnostics\\_which_wording_makes_the_model_answer.py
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
from campus_pu.llm.prompts import build_grounded_prompt, system_prompt_in  # noqa: E402

STUDENT = "241337037@student.presidency.edu.bd"
QUESTION = (
    "What do I need to include in the Assignment on Pathao's Web "
    "Technologies for 263 CSE403.17 Internet and Web Technologies?"
)

ATTEMPTS = 8

#: The rule as it is worded now.
W1 = (
    "9. Some of the sources are the student's coursework: their "
    "assignments, their materials, and what their teachers posted in "
    "the course. A question about what an assignment asks for, or "
    "what to include in it, is answered from those. The teacher's "
    "posts often say what the work is about -- a post that lists the "
    "topics of a course's exam tells the student what the work on that "
    "topic is. If the work itself carries no description, say that in "
    "one line and then give what the teacher's post says about it; do "
    "not decline the whole question because that one line is missing.\n"
)

#: The same rule, said as an instruction rather than as a permission.
W2 = (
    "9. Some of the sources are the student's coursework: their "
    "assignments, their materials, and what their teachers posted in "
    "the course. A question about what an assignment asks for, or "
    "what to include in it, is answered from those. The teacher's "
    "posts say what the work is about -- a post that lists the topics "
    "of a course's exam tells the student what the work on that topic "
    "is. The assignment itself often carries no description in the "
    "classroom, and that is not a reason to refuse the question: say "
    "in one line that the classroom does not describe it, and then "
    "give what the teacher's post says about it. Answer this kind of "
    "question; do not decline it.\n"
)

#: The same rule, and the topics of a post named outright.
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

    from campus_pu.llm.prompts import _SYSTEM_PROMPT_TEMPLATE

    for name, rule in (("W1 as it is worded now", W1), ("W2", W2), ("W3", W3)):
        system_text = _SYSTEM_PROMPT_TEMPLATE.format(
            refusal=(
                "I could not find that in the Presidency University documents "
                "I have."
            ),
            advice=(
                " Then suggest which office the student should contact. Do not "
                "guess. Do not estimate."
            ),
            extra=rule,
        )
        system = system_prompt_in("", system_text)
        answered = 0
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
            if "could not find" in text.lower():
                declined += 1
                print(f"  attempt {attempt + 1}: declined")
            else:
                answered += 1
                print(f"  attempt {attempt + 1}: answered -- {text[:150]}")
        print()
        print(f"{name}: answered {answered}, declined {declined}")
        print()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
