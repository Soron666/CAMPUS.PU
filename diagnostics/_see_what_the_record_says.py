"""What does the record say about the question, and what does it offer?

The student asked "my marks 403".  The answer came back as the
**register** -- "the courses on your register are CSE401, CSE402,
CSE403, CSE437, CSE471, CSE491" -- and not as the mark, which is in the
file the teacher posted.

This prints the topics the question reads, the passages the record
builds for it, and what the retriever offers, so that what is chosen
and what is not can be seen.

Usage:
    python diagnostics/_see_what_the_record_says.py "my marks 403"
"""

from __future__ import annotations

import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

QUESTIONS = ["my marks 403", "CSE403 marks"]


def main() -> int:
    from campus_pu import personal
    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings

    settings = Settings.from_env()
    questions = sys.argv[1:] or QUESTIONS
    store = AccountStore(
        pathlib.Path(settings.accounts_db),
        master_key=pathlib.Path(settings.accounts_key),
    )
    user = store.get_user_by_email("241000001@student.presidency.edu.bd")

    for question in questions:
        print("=" * 74)
        print("Q:", question)
        print("=" * 74)
        print("topics read:", personal.detect_topics(question))
        print("course codes named:", sorted(personal._course_codes_in(question)))
        print("bare numbers written:", sorted(personal._bare_course_numbers(question)))

        layer = personal.PersonalResolver(
            account_store=store, user=user, settings=settings
        )
        try:
            context = layer.collect(question)
        except Exception as error:  # noqa: BLE001 - the diagnostic is the point
            print("the record could not be read:", error)
            continue
        print("--- the record's own passages ---")
        for source in getattr(context, "sources", []) or []:
            title = getattr(source, "title", "")
            text = str(getattr(source, "text", "") or "")
            print(f"  [{title}]")
            for line in text.split("\n")[:6]:
                print(f"      {line[:150]}")
        print("--- what the retriever offers ---")
        from campus_pu.corpus.store import IndexStore
        from campus_pu.retrieval.hybrid import HybridRetriever

        retriever = HybridRetriever(IndexStore(settings).load(), settings)
        for hit in retriever.search(question).hits[:6]:
            chunk = hit.chunk
            print(
                f"  {chunk.chunk_id:44} | {chunk.title[:34]:34} | "
                f"{str(chunk.text)[:70]!r}"
            )
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
