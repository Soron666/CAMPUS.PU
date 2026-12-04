"""The prompt the model is given for "my marks 403".

The panel answers with the passage quoted instead of with the model's
own words, and the API answers with the model's words.  The question is
the same, so the difference has to be in what the model is shown.

This prints the prompt as the service builds it.

Usage:
    python diagnostics/_the_prompt_for_the_question.py "my marks 403"
"""

from __future__ import annotations

import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

QUESTION = sys.argv[1] if len(sys.argv) > 1 else "my marks 403"


def main() -> int:
    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings
    from campus_pu.corpus.store import IndexStore
    from campus_pu.grounding.answerer import GroundedAssistant
    from campus_pu.llm.prompts import build_grounded_prompt
    from campus_pu.llm.provider import build_provider
    from campus_pu.personal import PersonalResolver
    from campus_pu.retrieval.hybrid import HybridRetriever

    settings = Settings.from_env()
    store = AccountStore(
        pathlib.Path(settings.accounts_db), master_key=pathlib.Path(settings.accounts_key)
    )
    user = store.get_user_by_email("241337037@student.presidency.edu.bd")
    resolver = PersonalResolver(account_store=store, user=user, settings=settings)
    context = resolver.collect(QUESTION)

    retriever = HybridRetriever(IndexStore(settings).load(), settings)
    assistant = GroundedAssistant(retriever, build_provider(settings), settings)
    prepared = assistant._prepare(QUESTION, personal=context)

    print("named course:", prepared.named_course)
    print("search sufficient:", prepared.search.sufficient)
    print("personal sources:", len(prepared.personal_sources))
    print("hits:", len(prepared.hits))
    print()
    print("=" * 74)
    print("THE PROMPT")
    print("=" * 74)
    sources = []
    for source in prepared.personal_sources:
        sources.append((getattr(source, "label", ""), getattr(source, "text", "")))
    for hit in prepared.hits:
        sources.append(
            (f"S{len(sources) - len(prepared.personal_sources) + 1}", hit.chunk.text)
        )
    prompt = build_grounded_prompt(QUESTION, sources)
    print(prompt)
    print()
    print("=" * 74)
    print("WHAT THE MODEL SAYS")
    print("=" * 74)
    provider = build_provider(settings)
    result = provider.generate(prompt, system=assistant._system_prompt(prepared))
    print(result.text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
