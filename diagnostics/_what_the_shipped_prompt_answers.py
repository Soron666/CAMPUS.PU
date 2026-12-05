"""What does the model answer to the Pathao question, as it is shipped?

The experiment that found the prompt that works used a hand-written
system prompt and five passages.  The service ships a different prompt
and one passage.  This asks the same question with **exactly** what the
service sends -- the real ``SYSTEM_PROMPT_COURSEWORK``, the real
``build_grounded_prompt``, and the classroom passage the service itself
read -- and prints the answer.

The classroom is read from the copy the **service** kept, so the posts
with their bodies are there: the browser reading that fills them
belongs to the service, not to this process.

Run it with the live virtual environment:

    "C:\\Users\\Rasel-HR\\Desktop\\CAMPUS.PU (7)\\CAMPUS.PU\\.venv\\Scripts\\python.exe" ^
        diagnostics\\_what_the_shipped_prompt_answers.py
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
from campus_pu.grounding import answerer as answerer_module  # noqa: E402
from campus_pu.llm import build_provider  # noqa: E402
from campus_pu.llm.prompts import (  # noqa: E402
    SYSTEM_PROMPT,
    SYSTEM_PROMPT_COURSEWORK,
    build_grounded_prompt,
    system_prompt_in,
)

STUDENT = "241000001@student.presidency.edu.bd"
QUESTION = (
    "What do I need to include in the Assignment on Pathao's Web "
    "Technologies for 263 CSE403.17 Internet and Web Technologies?"
)


def the_classroom(settings) -> list[tuple[str, str]]:
    """The classroom passage, as the service would build it."""

    accounts = Accounts(settings, {})
    user = accounts.store.get_user_by_email(STUDENT)
    resolver = accounts.resolver(user)
    # The copy the service kept, so the posts with their bodies are there.
    original = personal_live_record(resolver)
    answerer_module  # keep the import used
    return resolver, user, original


def personal_live_record(resolver):
    """The live reader, to be swapped out."""

    return type(resolver)._live_record


def main() -> int:
    settings = Settings.from_env()
    llm_settings.apply(settings)
    provider = build_provider(settings)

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

    sources = [(source.label, source.text) for source in context.sources]
    print("== the passages the service would send ==")
    for label, text in sources:
        print(f" - {label}: {len(text)} chars")
    print()

    prompt = build_grounded_prompt(QUESTION, sources)
    print("== the user prompt as it is sent ==")
    print(prompt[:2600])
    print()

    for name, system_text in (
        ("the prompt as it is shipped", SYSTEM_PROMPT_COURSEWORK),
        ("the ordinary prompt", SYSTEM_PROMPT),
    ):
        print("=" * 72)
        print("##", name)
        print("=" * 72)
        result = provider.generate(
            prompt,
            system=system_prompt_in("", system_text),
            temperature=0.2,
            max_tokens=1200,
        )
        print("ok:", result.ok, "| model:", result.model)
        if result.error:
            print("error:", result.error[:300])
        print(result.text[:2500])
        print()

    # -- how often does it decline? ---------------------------------------
    #
    # The model is stochastic, and a decline used to show the student a
    # wall of quoted passages -- so the rate is measured, not assumed.
    print("=" * 72)
    print("## the shipped prompt, asked again and again")
    print("=" * 72)
    answered = 0
    declined = 0
    for attempt in range(8):
        result = provider.generate(
            prompt,
            system=system_prompt_in("", SYSTEM_PROMPT_COURSEWORK),
            temperature=0.2,
            max_tokens=1200,
        )
        text = (result.text or "").strip()
        if "could not find" in text.lower():
            declined += 1
            print(f"  attempt {attempt + 1}: declined")
        else:
            answered += 1
            print(f"  attempt {attempt + 1}: answered -- {text[:160]}")
    print()
    print(f"answered {answered}, declined {declined}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
