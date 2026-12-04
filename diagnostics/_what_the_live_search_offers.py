"""What the live search offers for a question about a mark.

"my marks 403" was answered with the student's own row -- the join by
id works -- but with the row of the **older** copy of the sheet, the one
whose row stops before the mark.  The fuller row is the one that was
filled in, so the question is which rows the search brought.

This asks the live install's own assistant, so the answer is the one the
service would use.

Usage:
    python diagnostics/_what_the_live_search_offers.py "my marks 403"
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
    from campus_pu.llm.provider import build_provider
    from campus_pu.personal import PersonalResolver
    from campus_pu.retrieval.hybrid import HybridRetriever

    settings = Settings.from_env()
    store = AccountStore(
        pathlib.Path(settings.accounts_db), master_key=pathlib.Path(settings.accounts_key)
    )
    user = store.get_user_by_email("241000001@student.presidency.edu.bd")
    resolver = PersonalResolver(account_store=store, user=user, settings=settings)
    context = resolver.collect(QUESTION)
    print("topics:", context.topics)
    print("student id:", context.student_id)
    print("register:", [course.code for course in context.register])

    index = IndexStore(settings).load()
    retriever = HybridRetriever(index, settings)
    assistant = GroundedAssistant(retriever, build_provider(settings), settings)
    prepared = assistant._prepare(QUESTION, personal=context)
    print("named course:", prepared.named_course)
    print("search sufficient:", prepared.search.sufficient, prepared.search.reason)
    print("shown hits:", len(prepared.hits))
    for position, hit in enumerate(prepared.hits):
        print(
            f"  S{position + 1} {hit.chunk.chunk_id:52} "
            f"authority={hit.chunk.authority!r} score={hit.score:.4f}"
        )
    print("--- every hit the search returned:")
    for position, hit in enumerate(prepared.search.hits):
        print(
            f"  [{position}] {hit.chunk.chunk_id:52} "
            f"authority={hit.chunk.authority!r} score={hit.score:.4f}"
        )
    found = assistant._supplied_passage(prepared)
    print("--- the supplied passage:")
    if found is None:
        print("  none")
    else:
        hit, position, blocks, own = found
        print("  chunk:", hit.chunk.chunk_id, "| own:", own, "| position:", position)
        for block in blocks:
            print("   ", block[:160])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
