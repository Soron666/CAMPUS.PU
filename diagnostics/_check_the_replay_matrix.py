"""Which of the two pulls the answer back into Bangla?

The replay asks for English, rule 6 says English, and the answer comes
back in Bangla.  Two things are in front of the model that are not in
the plain case: the student's own passages, and the conversation block
-- and the conversation block holds the **previous Bangla answer**.

This asks the same question with the same English rule, four ways:
alone, with the conversation, with the record, and with both.  The
answers go to a file, because the console cannot hold Bangla.
"""

from __future__ import annotations

import pathlib
import sys
import time

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

QUESTION = "আমার পরবর্তী পরীক্ষা কবে?"
BANGLA_ANSWER = "আপনার পরবর্তী পরীক্ষাগুলো হলো [P3]:"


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
    context = resolver.collect(QUESTION)

    conversation = Conversation()
    conversation.add(QUESTION, BANGLA_ANSWER)

    out: list[str] = []
    for label, history, personal in (
        ("alone", None, None),
        ("with the conversation", conversation, None),
        ("with the record", None, context),
        ("with both", conversation, context),
    ):
        started = time.perf_counter()
        answer = assistant.ask(
            QUESTION,
            language="english",
            history=history,
            personal=personal,
        )
        took = time.perf_counter() - started
        text = str(answer.text)
        bangla = any("\u0980" <= ch <= "\u09ff" for ch in text)
        out.append("=" * 70)
        out.append(f"{label} ({took:.1f}s) -> in Bangla: {bangla}")
        out.append(text[:500])
    accounts.close()
    path = pathlib.Path(__file__).with_name("_replay_matrix.txt")
    path.write_text("\n".join(out), encoding="utf-8")
    print("written:", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
