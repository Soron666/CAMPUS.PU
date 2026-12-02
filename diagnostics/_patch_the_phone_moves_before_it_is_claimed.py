"""Move the phone first, then let somebody own it.

The phone is recorded against the account that linked it.  A phone that
was linked before that record existed has no owner -- and an unowned
phone is a phone that nobody reads: the bridge is not started, so
nothing arrives.

But the session of a phone that was linked before is still **in the old
place**: the phone moved in with the accounts, and moving it is what
the service does when it starts the bridge -- which it will not do,
because nobody owns the phone, which is because the session is not
where the phone now lives.  A knot, and the knot is untied by moving
the phone **first**.

So the phone is moved before anybody is asked to own it, and the move
is a public thing the service does on the way up.

Run this once; it is atomic per file.
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")

LINK = ROOT / "campus_pu" / "integrations" / "whatsapp_link.py"

LINK_EDITS = (
    (
        """    def _move_the_old_session(self) -> None:
""",
        """    def move_the_phone(self) -> None:
""",
    ),
    (
        """            self._move_the_old_session()
            self.root.mkdir(parents=True, exist_ok=True)
""",
        """            self.move_the_phone()
            self.root.mkdir(parents=True, exist_ok=True)
""",
    ),
)

API_ACCOUNTS = ROOT / "campus_pu" / "api" / "accounts.py"

API_ACCOUNTS_EDITS = (
    (
        """        link = self.whatsapp_link
        if not link.session_exists():
            return
        store = self.store
""",
        """        link = self.whatsapp_link
        # The phone moves first.  A phone that was linked before the
        # project kept a record of it is still in the place it was
        # linked in, and the service will not start the bridge for a
        # phone nobody owns -- so the phone is moved before anybody is
        # asked to own it.
        link.move_the_phone()
        if not link.session_exists():
            return
        store = self.store
""",
    ),
)


def apply(path: pathlib.Path, edits, label: str) -> bool:
    """Put the changes into one file.  Nothing is written if one is missing."""

    raw = path.read_bytes().decode("utf-8")
    crlf = b"\r\n" in raw.encode("utf-8")
    text = raw.replace("\r\n", "\n")
    for old, new in edits:
        if old not in text:
            print(f"SKIPPED {label}: something was not found:")
            print("   ", old.strip().splitlines()[0][:100])
            return False
        text = text.replace(old, new, 1)
    data = text.encode("utf-8")
    if crlf:
        data = data.replace(b"\n", b"\r\n")
    path.write_bytes(data)
    print("patched", label)
    return True


def main() -> int:
    apply(LINK, LINK_EDITS, "whatsapp_link.py")
    apply(API_ACCOUNTS, API_ACCOUNTS_EDITS, "api/accounts.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
