"""What does the classroom record hold, work by work?

The student was told "Nothing is missing: every assignment in your
classrooms has been turned in or graded" and says they still have an
assignment to hand in.  So this prints every piece of work the record
holds, with its state, its due date and what the code makes of it.

Usage:
    python diagnostics/_what_the_classroom_holds.py
"""

from __future__ import annotations

import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))


def main() -> int:
    from campus_pu.accounts import AccountStore
    from campus_pu.commands import is_assignment, is_turned_in, state_in_words, state_is_unknown
    from campus_pu.config import Settings
    from campus_pu.personal import PersonalResolver

    settings = Settings.from_env()
    store = AccountStore(
        pathlib.Path(settings.accounts_db), master_key=pathlib.Path(settings.accounts_key)
    )
    user = store.get_user_by_email("241337037@student.presidency.edu.bd")
    resolver = PersonalResolver(account_store=store, user=user, settings=settings)
    records = resolver.command_records()

    print("unread sources:", records.unread_sources)
    print("courses:", len(records.courses))
    for course in records.courses:
        print()
        print("=" * 74)
        print("COURSE:", course.get("name"), "| id:", course.get("id"))
        if course.get("error"):
            print("  error:", course["error"])
        works = course.get("assignments") or []
        print("  works:", len(works))
        for work in works:
            print(
                f"   - {str(work.get('title'))[:60]!r:62} due={work.get('due')!r} "
                f"type={work.get('type')!r} state={work.get('state')!r}"
            )
            print(
                f"       assignment={is_assignment(work)} turned_in={is_turned_in(work)} "
                f"unknown={state_is_unknown(work)} words={state_in_words(work)!r}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
