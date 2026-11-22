"""One-off patch: serialise the account database across threads.

FastAPI runs a sync endpoint in a threadpool, so two requests can be
in the account store at the same time and on different threads.  The
sqlite3 connection was created in one thread and used in another,
which sqlite refuses.

The fix is the standard one: one connection, opened with
``check_same_thread=False``, and every method that touches it wrapped
in a re-entrant lock.  The decorator is added to the methods that
read or write; the ones that only read attributes are left alone.
"""

from __future__ import annotations

import re
from pathlib import Path

TARGET = Path(__file__).resolve().parent.parent / "campus_pu" / "accounts.py"

#: The methods that touch the database, in the order they appear.
METHODS = [
    "_create_schema",
    "close",
    "create_user",
    "get_user",
    "get_user_by_email",
    "authenticate",
    "_row_to_user",
    "connect",
    "disconnect",
    "connector_for",
    "start_session",
    "user_for_token",
    "end_session",
    "prune_sessions",
    "set_record",
    "get_record",
]


def main() -> int:
    source = TARGET.read_text(encoding="utf-8")

    if "_serialised" in source:
        print("already patched")
        return 0

    # 1. the imports
    source = source.replace(
        "import sqlite3\nfrom dataclasses import dataclass, field",
        "import sqlite3\nimport threading\nfrom dataclasses import dataclass, field",
        1,
    )

    # 2. the decorator, placed just before the User dataclass
    decorator = '''def _serialised(method):
    """Run a method with the account database's lock held.

    One connection, many threads: sqlite3 refuses a connection used from
    a thread other than the one that made it, and even with
    ``check_same_thread=False`` two writers would interleave.  The lock
    is re-entrant because one method calls another.
    """

    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)

    return wrapper


'''
    source = source.replace(
        "@dataclass\nclass User:",
        decorator + "@dataclass\nclass User:",
        1,
    )
    source = source.replace(
        "import hashlib\nimport hmac",
        "import functools\nimport hashlib\nimport hmac",
        1,
    )

    # 3. the lock and the connection
    source = source.replace(
        '        self._master = secret_box.load_or_create_master_key(self._master_path)\n'
        "        self._connection = sqlite3.connect(str(self.path))",
        '        self._master = secret_box.load_or_create_master_key(self._master_path)\n'
        "        self._lock = threading.RLock()\n"
        "        self._connection = sqlite3.connect(str(self.path), check_same_thread=False)",
        1,
    )

    # 4. decorate the methods
    for name in METHODS:
        pattern = re.compile(
            r"^(    )(def " + re.escape(name) + r"\()", re.MULTILINE
        )
        if not pattern.search(source):
            print(f"!! method not found: {name}")
            return 1
        source = pattern.sub(r"\1@_serialised\n\1\2", source, count=1)

    TARGET.write_text(source, encoding="utf-8")
    print(f"patched {len(METHODS)} methods")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
