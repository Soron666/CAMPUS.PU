"""Give the phone on this machine to the account that owns it.

The phone is recorded against the account that scanned the code.  A
phone that was linked **before** that record existed -- or by a copy of
CAMPUS.PU that has since been replaced -- has no owner, and an unowned
phone is a phone that nobody reads: the messages on it go nowhere and
the bridge is not even started.

So when the service starts and finds a session on disk that no account
has claimed, the account that signed in last takes it.  One machine,
one phone, one account -- and the student who linked their phone does
not have to link it again because the project learned to keep a record
of it.

The panel says whose phone it is, and the student can give it back.

Run this once; it is atomic per file.
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")

ACCOUNTS = ROOT / "campus_pu" / "accounts.py"

ACCOUNTS_EDITS = (
    (
        """    @_serialised
    def phone_owner(self) -> User | None:
""",
        """    @_serialised
    def most_recent_user(self) -> User | None:
        \"\"\"The account that signed in last.

        It is the one a phone on this machine belongs to when nobody has
        claimed it: one machine, one phone, one account.  The sign-in
        time is what says who has been using the service.
        \"\"\"

        row = self._connection.execute(
            "SELECT id FROM users ORDER BY last_login_at DESC, id DESC LIMIT 1"
        ).fetchone()
        if row is None:
            return None
        return self.get_user(int(row["id"]))

    @_serialised
    def phone_owner(self) -> User | None:
""",
    ),
)

LINK = ROOT / "campus_pu" / "integrations" / "whatsapp_link.py"

LINK_EDITS = (
    (
        """    def _move_the_old_session(self) -> None:
""",
        """    def session_exists(self) -> bool:
        \"\"\"Is there a phone linked on this machine?

        The session is the phone's own identity here: it is what the
        bridge reconnects with, so it is what says there is a phone to
        read at all.
        \"\"\"

        try:
            return self.session_dir.is_dir() and any(self.session_dir.iterdir())
        except OSError:
            return False

    def phone_number(self) -> str:
        \"\"\"The number of the linked phone, if the bridge has said.

        It is read from the bridge's own status file, because the bridge
        is the one that knows it.  It is the number and nothing else:
        no secret, nothing that could be used to reach the phone.
        \"\"\"

        return str(self._status_from_file().get("phone") or "")

    def _move_the_old_session(self) -> None:
""",
    ),
)

API_ACCOUNTS = ROOT / "campus_pu" / "api" / "accounts.py"

API_ACCOUNTS_EDITS = (
    (
        """    # -- who is asking --------------------------------------------------
""",
        """    # -- the linked phone -------------------------------------------------

    def adopt_the_phone(self) -> None:
        \"\"\"Give the phone on this machine to the account that owns it.

        The phone is recorded against the account that linked it.  A
        phone that was linked before that record existed -- or by a copy
        of CAMPUS.PU that has since been replaced -- has no owner, and an
        unowned phone is a phone that nobody reads: the messages on it go
        nowhere and the bridge is not even started.

        So the account that signed in last takes it.  One machine, one
        phone, one account, and the student who linked their phone does
        not have to link it again because the project learned to keep a
        record of it.
        \"\"\"

        link = self.whatsapp_link
        if not link.session_exists():
            return
        store = self.store
        if store.phone_owner() is not None:
            return
        user = store.most_recent_user()
        if user is None:
            return
        store.link_phone(
            user,
            account=link.phone_number(),
            extra={"state": "linked", "adopted": True},
        )

    # -- who is asking --------------------------------------------------
""",
    ),
)

APP = ROOT / "campus_pu" / "api" / "app.py"

APP_EDITS = (
    (
        """    @app.on_event("startup")
    def _start_phone() -> None:
        nonlocal phone_thread
        if not settings.connector_refresh_enabled:
            return
        phone_thread = PhoneWatcher(
""",
        """    @app.on_event("startup")
    def _start_phone() -> None:
        nonlocal phone_thread
        if not settings.connector_refresh_enabled:
            return
        # A phone that was linked before the service knew whose it was
        # has no owner, and an unowned phone is a phone that nobody
        # reads.  The account that signed in last takes it, so a student
        # who has already linked their phone does not have to link it
        # again.
        try:
            accounts.adopt_the_phone()
        except Exception:  # noqa: BLE001 - the phone is optional
            pass
        phone_thread = PhoneWatcher(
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
    apply(ACCOUNTS, ACCOUNTS_EDITS, "accounts.py")
    apply(LINK, LINK_EDITS, "whatsapp_link.py")
    apply(API_ACCOUNTS, API_ACCOUNTS_EDITS, "api/accounts.py")
    apply(APP, APP_EDITS, "api/app.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
