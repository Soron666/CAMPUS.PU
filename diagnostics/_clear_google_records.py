"""Throw away the cached Google records.

The record of the classroom and of the calendar is kept, so that an
answer does not have to read Google again.  When the reader changed,
the record that was kept was the one the old reader made, and the
answer quoted it.  This takes the record away, so the next answer is
made from a fresh reading.
"""

from __future__ import annotations

import pathlib
import sys

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))


def main() -> int:
    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings

    # The accounts live in one place on the machine now, and the running
    # service reads that place -- so the session is started **there**, or
    # the service is asked as a stranger.
    settings = Settings.from_env()
    store = AccountStore(
        pathlib.Path(settings.accounts_db),
        master_key=pathlib.Path(settings.accounts_key),
    )
    for user in store.list_users():
        for key in ("classroom", "calendar"):
            try:
                store.delete_record(user, key)
                print("removed the", key, "record of", user.email)
            except Exception as error:  # noqa: BLE001
                print("could not remove the", key, "record:", error)
    store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
