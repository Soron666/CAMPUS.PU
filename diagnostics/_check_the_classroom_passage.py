"""What does the classroom passage actually look like?

The command list is fixed -- a lecture is not an assignment -- but the
model reads the classroom **passage** too, and it put every lecture
under "Assignments for course ...".  This prints the passage, so the
passage can be written so that the model cannot misread it.
"""

from __future__ import annotations

import pathlib
import sys

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

QUESTION = "What assignments do I have?"


def main() -> int:
    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings
    from campus_pu.personal import PersonalResolver

    # The accounts live in one place on the machine now, and the running
    # service reads that place -- so the session is started **there**, or
    # the service is asked as a stranger.
    settings = Settings.from_env()
    store = AccountStore(
        pathlib.Path(settings.accounts_db),
        master_key=pathlib.Path(settings.accounts_key),
    )
    user = store.list_users()[0]
    resolver = PersonalResolver(account_store=store, user=user)
    context = resolver.collect(QUESTION)
    store.close()
    out: list[str] = []
    for source in context.sources:
        out.append("=" * 70)
        out.append(f"{source.label} | {source.title}")
        out.append(str(source.text)[:6000])
    path = pathlib.Path(__file__).with_name("_classroom_passage.txt")
    path.write_text("\n".join(out), encoding="utf-8")
    print("written:", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
