"""Why does one phrasing find the syllabus and another does not?

"what is my exam syllabus" comes back as *"the exam page of your SIMS
could not be read"*, while "csc final exam syllabus" comes back with
the whole of the teacher's own post about it.  The two are the same
question, so something between the words and the answer is deciding
differently.

This traces each phrasing: the topics it is read as, which collectors
run, the notes that are written, and the passages that are handed to the
model.
"""

from __future__ import annotations

import pathlib
import sys

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

QUESTIONS = [
    "what is my exam syllabus",
    "my exam syllabus",
    "csc final exam syllabus",
    "CSE437 final exam syllabus",
    "what have I missed today",
    "my CSC 403 result",
]


def main() -> int:
    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings
    from campus_pu.personal import PersonalResolver, detect_topics

    # The accounts live in one place on the machine now, and the running
    # service reads that place -- so the session is started **there**, or
    # the service is asked as a stranger.
    settings = Settings.from_env()
    store = AccountStore(
        pathlib.Path(settings.accounts_db),
        master_key=pathlib.Path(settings.accounts_key),
    )
    try:
        user = store.list_users()[0]
        for question in QUESTIONS:
            print("=" * 70)
            print("Q:", question)
            print("   topics from the words alone:", detect_topics(question))
            resolver = PersonalResolver(account_store=store, user=user)
            context = resolver.collect(question)
            print("   the record's own question?:", context.personal_record_question)
            print("   the passages that were gathered:")
            for passage in context.sources:
                print(
                    "      -",
                    str(getattr(passage, "label", ""))[:6],
                    "|",
                    str(getattr(passage, "document", ""))[:40],
                    "|",
                    str(getattr(passage, "text", ""))[:70].replace("\n", " "),
                )
            print("   notes:")
            for note in context.notes:
                print("      *", str(note)[:160])
    finally:
        store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
