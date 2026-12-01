"""The replay, with the student's own record in front of the model.

The model obeys "Answer in English" when it is asked alone -- and the
replay still came back in Bangla.  The one thing the replay had that
the plain probe did not is the **personal passages**: the student's own
SIMS schedule.

This asks the same question, with the same English rule, with the
student's own record in front of the model, and prints what came back.
"""

from __future__ import annotations

import pathlib
import sys
import time

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

QUESTION = "আমার পরবর্তী পরীক্ষা কবে?"


def main() -> int:
    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings
    from campus_pu.conversation import Conversation
    from campus_pu.corpus.store import IndexStore
    from campus_pu import llm_settings
    from campus_pu.grounding.answerer import build_assistant
    from campus_pu.llm.http_providers import GeminiProvider
    from campus_pu.personal import PersonalResolver
    from campus_pu.retrieval.hybrid import HybridRetriever

    # The accounts live in one place on the machine now, and the running
    # service reads that place -- so the session is started **there**, or
    # the service is asked as a stranger.
    settings = Settings.from_env()
    key = llm_settings.saved_key(settings)
    if not key:
        print("no key in this install")
        return 1
    llm_settings.apply(settings)
    store = IndexStore(settings)
    retriever = HybridRetriever(store.load(), settings)
    provider = GeminiProvider(model=settings.llm_model, api_key=key)
    assistant = build_assistant(settings, retriever, provider)

    accounts = AccountStore(
        pathlib.Path(settings.accounts_db),
        master_key=pathlib.Path(settings.accounts_key),
    )
    user = accounts.list_users()[0]
    resolver = PersonalResolver(account_store=accounts, user=user)
    started = time.perf_counter()
    context = resolver.collect(QUESTION)
    print(f"the record was read in {time.perf_counter() - started:.1f}s")
    for passage in context.sources:
        print("   ", passage.label, "|", str(passage.text)[:70].replace("\n", " "))

    conversation = Conversation()
    conversation.add(QUESTION, "আপনার পরবর্তী পরীক্ষাগুলো হলো [P3]:")

    started = time.perf_counter()
    answer = assistant.ask(
        QUESTION,
        language="english",
        history=conversation,
        personal=context,
    )
    took = time.perf_counter() - started
    text = str(answer.text)
    bangla = any("\u0980" <= ch <= "\u09ff" for ch in text)
    print("=" * 70)
    print(f"the answer ({took:.1f}s) -> in Bangla: {bangla}")
    print(text[:700])
    for warning in answer.warnings:
        print("   warning:", warning[:160])
    accounts.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
