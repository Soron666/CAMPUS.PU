"""The whole of the passage the exam question is answered from.

The picker said "none" for the Bangla question, and the reason may be
in the passage itself: the window cut around the asked words may have
left out the rows that answer the question.  This writes the whole
passage out, so the window can be chosen against what is really there.
"""

from __future__ import annotations

import pathlib
import sys

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

QUESTION = "আমার পরবর্তী পরীক্ষা কবে?"


def main() -> int:
    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings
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
    accounts.close()

    prepared = assistant._prepare(QUESTION, language="english", personal=context)
    asked = assistant._asked_words(QUESTION, prepared.groups)
    out: list[str] = []
    out.append("the asked words: " + ", ".join(sorted(asked)))
    for source in prepared.personal_sources:
        body = str(getattr(source, "text", "") or "")
        out.append("=" * 70)
        out.append(f"{source.label} | {source.title} | {len(body)} chars")
        out.append("--- the whole passage ---")
        out.append(body)
        out.append("--- the window the model is shown ---")
        out.append(assistant._excerpt(body, asked, 1500))
    path = pathlib.Path(__file__).with_name("_the_exam_passage.txt")
    path.write_text("\n".join(out), encoding="utf-8")
    print("written:", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
