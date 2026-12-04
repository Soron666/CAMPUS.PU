"""Does the record's own sentence stop the model before it reads the sheet?

P1 says "Your SIMS transcript holds no grade for CSE403."  The model was
shown the student's own row with the mark in it and still said "I could
not find that in the Presidency University documents I have" -- because
the question is about the student, and the record says the student has
no grade.

So the record's sentence is tried three ways here, with the model's own
row as the only passage beside it:

* as it is now;
* with "yet" and the reason -- a running semester's grade is often
  given in a marks sheet before it is entered in the transcript;
* with the passage naming the sheet the row came from.

Usage:
    python diagnostics/_does_the_record_stop_the_model.py
"""

from __future__ import annotations

import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

QUESTION = "my marks 403"
ROW = (
    "CSE403-17 Evaluations No.: 9; Id: 241337037; "
    "Student Name: Md.Ragib Shriyer Soron; Mid Exam: 25"
)

AS_IT_IS = (
    "Your SIMS transcript holds no grade for CSE403.\n"
    "The register shows CSE403 for Fall-26, and no grade has been entered "
    "for it in the transcript."
)

WITH_YET = (
    "Your SIMS transcript holds no grade for CSE403 yet.\n"
    "The register shows CSE403 for Fall-26 -- a course of the running "
    "semester, whose marks are usually given in a sheet before they are "
    "entered in the transcript."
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
    provider = build_provider(settings)

    profile = [
        (getattr(source, "label", ""), getattr(source, "text", ""))
        for source in prepared.personal_sources
        if getattr(source, "label", "") != "P1"
    ]
    sheet = ROW
    sheet_named = "CSE403.17 marks till mid.pdf\n" + ROW
    sheet_in_the_table = (
        "CSE403.17 marks till mid.pdf\n"
        "CSE403-17 Evaluations No.: 5; Id: 241077037; Student Name: Pritom Kumar Saha; Mid Exam: 12\n\n"
        "CSE403-17 Evaluations No.: 6; Id: 241118037; Student Name: Razu Ahmed; Mid Exam: 29\n\n"
        "CSE403-17 Evaluations No.: 7; Id: 241121037; Student Name: Konika Tasnim; Mid Exam: 26\n\n"
        "CSE403-17 Evaluations No.: 8; Id: 241162038; Student Name: Mahim Islam; Mid Exam: 11\n\n"
        "CSE403-17 Evaluations No.: 9; Id: 241337037; Student Name: Md.Ragib Shriyer Soron; Mid Exam: 25\n\n"
        "CSE403-17 Evaluations No.: 10; Id: 241386038; Student Name: Md. Arif Hosen; Mid Exam: 22"
    )

    variants = {
        "the old sentence, the row alone": (AS_IT_IS, sheet),
        "the new sentence, the row alone": (WITH_YET, sheet),
        "the new sentence, the row under the file's name": (WITH_YET, sheet_named),
        "the new sentence, the row in the table": (WITH_YET, sheet_in_the_table),
    }
    for name, (results, the_sheet) in variants.items():
        prompt = build_grounded_prompt(
            QUESTION, [("P1", results)] + profile + [("S1", the_sheet)]
        )
        result = provider.generate(prompt, system=assistant._system_prompt(prepared))
        print()
        print("=" * 74)
        print(name + " -- the row first")
        print("=" * 74)
        prompt = build_grounded_prompt(
            QUESTION, [("S1", the_sheet), ("P1", results)] + profile
        )
        result = provider.generate(prompt, system=assistant._system_prompt(prepared))
        print()
        print("=" * 74)
        print(name)
        print("=" * 74)
        print(result.text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
