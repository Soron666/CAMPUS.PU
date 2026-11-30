"""Clear the conversations of the throwaway account.

The check account had two threads left in it.  There is no endpoint for
removing every conversation of one account -- a student removes one at
a time -- so this asks the store directly, with the same class the
service uses and the same lock.

It is a cleanup script for a test account, and it says so at the top.
"""

from __future__ import annotations

import sys
from pathlib import Path

DATA = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(
    r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU\data"
)
EMAIL = "campus.pu.check@gmail.com"


def main() -> None:
    # The package is not installed in the venv: it is found by being in
    # the working directory, so that is put on the path here.
    sys.path.insert(0, str(DATA.parent))

    from campus_pu.accounts import AccountStore

    store = AccountStore(DATA / "accounts.db", master_key=DATA / "master.key")
    user = store.get_user_by_email(EMAIL)
    if user is None:
        print("the test account is not there")
        return
    removed = store.delete_conversations(user)
    print("removed", removed, "conversation(s) of", EMAIL)
    store.close()


if __name__ == "__main__":
    main()
