"""What evidence makes the model answer "my marks 403"?

The model was shown six passages: two of them the *label* of a file
("This is the file ... and this is what it says"), three of them the
rows of the **older** copy of the sheet, and one of them the rows of
the newer copy -- which is where the student's own row with the mark
in it is.  The model answered with the two labels.

So the evidence is tried three ways here, and the model is asked each
time:

* every passage, as it is now;
* only the passage that holds the student's own row;
* that same passage with only the row in it.

Usage:
    python diagnostics/_which_evidence_answers.py
"""

from __future__ import annotations

import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

QUESTION = "my marks 403"
STUDENT_ID = "241337037"
ROW = (
    "CSE403-17 Evaluations No.: 9; Id: 241337037; "
    "Student Name: Md.Ragib Shriyer Soron; Mid Exam: 25"
)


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

    personal = [
        (getattr(source, "label", ""), getattr(source, "text", ""))
        for source in prepared.personal_sources
    ]
    provider = build_provider(settings)

    own = [
        hit
        for hit in prepared.hits
        if STUDENT_ID in (hit.chunk.text or "") and "Mid Exam: 25" in (hit.chunk.text or "")
    ]
    print("the passage that holds the row with the mark:", [h.chunk.chunk_id for h in own])

    variants = {
        "every passage, as it is now": [
            (f"S{index + 1}", hit.chunk.text) for index, hit in enumerate(prepared.hits)
        ],
        "only the passage with the row": [
            ("S1", own[0].chunk.text) for hit in own[:1]
        ],
        "that passage, with only the row in it": [
            ("S1", ROW)
        ],
    }
    for name, corpus in variants.items():
        prompt = build_grounded_prompt(QUESTION, personal + corpus)
        result = provider.generate(prompt, system=assistant._system_prompt(prepared))
        print()
        print("=" * 74)
        print(name)
        print("=" * 74)
        print(result.text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
