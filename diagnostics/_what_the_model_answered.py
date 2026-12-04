"""What did the model actually answer?

The recommendation came back written by the model, but the chips and the
strip fell back to the rules -- and the rules answer when the model's
answer could not be read.  So this asks the model the same question and
prints the answer as it came.

Usage:
    python diagnostics/_what_the_model_answered.py
"""

from __future__ import annotations

import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

from campus_pu import tailor  # noqa: E402
from campus_pu.accounts import AccountStore  # noqa: E402
from campus_pu.config import Settings  # noqa: E402


def main() -> int:
    settings = Settings.from_env()
    from campus_pu import llm_settings

    llm_settings.apply(settings)
    store = AccountStore(
        pathlib.Path(settings.accounts_db),
        master_key=pathlib.Path(settings.accounts_key),
    )
    try:
        user = store.get_user_by_email("241000001@student.presidency.edu.bd")
        from campus_pu.personal import PersonalResolver

        resolver = PersonalResolver(
            account_store=store, user=user, settings=settings
        )
        records = resolver.command_records()
    finally:
        store.close()
    text = tailor.the_context(records)
    print("=== THE CONTEXT ===")
    print(text[:1200])

    model = tailor.the_model(settings)
    print()
    print("=== THE MODEL ===", model)
    if model is None:
        print("no model")
        return 1

    model.timeout = 30.0
    result = model.generate(
        tailor.the_prompt("what is my cgp", text),
        system=tailor.SYSTEM,
        temperature=0.2,
        max_tokens=500,
    )
    print("ok:", result.ok, "error:", result.error[:200])
    print("=== THE ANSWER ===")
    print(result.text)
    print("=== READ ===")
    for offer in tailor._read(result.text, 3):
        print(" -", offer.title, "|", offer.question, "|", offer.why)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
