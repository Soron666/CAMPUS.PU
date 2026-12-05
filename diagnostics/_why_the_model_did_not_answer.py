"""What did the model actually say, and why was it turned away?

The live service answered the Pathao question with the passages quoted
instead of an answer, and the warning said only that "the model did not
answer".  This runs the same question inside the live install, with the
same passages, and prints:

  * the passages the model was given, in the order it saw them;
  * the system prompt and the user prompt;
  * the model's own words;
  * every gate the answer went through.

So the reason is visible instead of guessed at.

Run it with the live virtual environment -- the retriever needs
fastembed, and without it every search looks insufficient:

    "C:\\Users\\Rasel-HR\\Desktop\\CAMPUS.PU (7)\\CAMPUS.PU\\.venv\\Scripts\\python.exe" ^
        diagnostics\\_why_the_model_did_not_answer.py
"""

from __future__ import annotations

import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

from campus_pu import accounts  # noqa: E402
from campus_pu.api.accounts import Accounts  # noqa: E402
from campus_pu.config import Settings  # noqa: E402
from campus_pu.grounding import answerer as answerer_module  # noqa: E402
from campus_pu.corpus.store import IndexStore  # noqa: E402
from campus_pu.llm import build_provider  # noqa: E402
from campus_pu.retrieval.hybrid import HybridRetriever  # noqa: E402

STUDENT = "241337037@student.presidency.edu.bd"
QUESTION = (
    "What do I need to include in the Assignment on Pathao's Web "
    "Technologies for 263 CSE403.17 Internet and Web Technologies?"
)

SEEN: dict[str, object] = {}


def watch() -> None:
    """Record what the model was asked and what it said."""

    original_finish = answerer_module.GroundedAssistant._finish
    original_system = answerer_module.GroundedAssistant._system_prompt
    original_refusal = answerer_module._looks_like_refusal

    def system_prompt(prepared):
        text = original_system(prepared)
        SEEN["system_prompt"] = text
        return text

    def looks_like_refusal(text):
        result = original_refusal(text)
        SEEN.setdefault("refusal_checks", []).append((text, result))
        return result

    def finish(self, prepared, **kwargs):
        SEEN["model_text"] = kwargs.get("text", "")
        SEEN["model_ok"] = kwargs.get("ok")
        SEEN["model_error"] = kwargs.get("error")
        SEEN["prepared"] = prepared
        return original_finish(self, prepared, **kwargs)

    answerer_module.GroundedAssistant._system_prompt = staticmethod(system_prompt)
    answerer_module.GroundedAssistant._finish = finish
    answerer_module._looks_like_refusal = looks_like_refusal


def main() -> int:
    watch()
    settings = Settings.from_env()
    store = IndexStore(settings)
    index = store.load()
    retriever = HybridRetriever(index, settings)
    assistant = answerer_module.build_assistant(
        settings, retriever, build_provider(settings)
    )

    accounts_store = accounts.AccountStore(
        pathlib.Path(settings.accounts_db),
        master_key=pathlib.Path(settings.accounts_key),
    )
    try:
        user = accounts_store.get_user_by_email(STUDENT)
        resolver = Accounts(settings, {}).resolver(user)
        personal = resolver.collect(QUESTION, [])
    finally:
        accounts_store.close()

    print("== the topics the question was read as ==")
    print("topics:", personal.topics)
    print("personal_question:", personal.personal_question)
    print("personal_record_question:", personal.personal_record_question)
    print("service_question:", personal.service_question)
    print()
    print("== the passages of the record ==")
    for source in personal.sources:
        print(f" - {source.label}: {source.title}")
        print(f"     {source.text[:300]}")
    print()

    answer = assistant.ask(QUESTION, personal=personal)

    print("== the passages the model was given ==")
    prepared = SEEN.get("prepared")
    if prepared is not None:
        for payload in prepared.source_payloads:
            print(f" - {payload.get('label')} | {payload.get('title')}")
    print()
    print("== the system prompt ==")
    print(SEEN.get("system_prompt", "")[:3000])
    print()
    print("== the model's own words ==")
    print(repr(SEEN.get("model_text"))[:4000])
    print()
    print("== the refusal checks ==")
    for text, result in SEEN.get("refusal_checks", []):
        print(f" - looks like a refusal: {result}")
        print(f"   {text[:1200]}")
    print()
    print("== the answer that was given ==")
    print(answer.text[:1500])
    print()
    print("== warnings ==")
    for warning in answer.warnings:
        print(" -", warning)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

