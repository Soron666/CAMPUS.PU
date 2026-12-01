"""The rest of the phone: where it lives, and what the panel says.

Two files the first patch left alone.

`config.py` was skipped because its comment starts with `#` and not
with `#:` -- the house style marks a field's own comment with `#:` and
a section's comment with `#`, and the anchor was written the wrong way
round.  Every edit is put in again here.

`api/accounts.py` was left for this patch because the phone is
reported **after** the loop over the doors the student authorises: it
is not one of them, and it must not be taken for one.  A panel that
says "your phone is not connected" while the phone is sitting there
linked is a lie.

Run this once; it is atomic per file.
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")

CONFIG = ROOT / "campus_pu" / "config.py"

CONFIG_EDITS = (
    (
        """    legacy_accounts_db: Path = PROJECT_ROOT / "data" / "accounts.db"
    legacy_accounts_key: Path = PROJECT_ROOT / "data" / "master.key"
""",
        """    legacy_accounts_db: Path = PROJECT_ROOT / "data" / "accounts.db"
    legacy_accounts_key: Path = PROJECT_ROOT / "data" / "master.key"
    #: The linked phone's own folder: the session, the bridge's files and
    #: the messages it has received.  It lives **with the accounts**, so a
    #: phone that is linked belongs to the account that linked it and
    #: follows that account from one copy of CAMPUS.PU to the next --
    #: the same rule the accounts themselves follow.
    phone_dir: Path = shared_accounts_dir() / "phone"
""",
    ),
    (
        """            self.legacy_accounts_db.parent,
            self.legacy_accounts_key.parent,
        ):
""",
        """            self.legacy_accounts_db.parent,
            self.legacy_accounts_key.parent,
            self.phone_dir,
        ):
""",
    ),
    (
        """            legacy_accounts_db=pick("legacy_accounts_db", Path),
            legacy_accounts_key=pick("legacy_accounts_key", Path),
""",
        """            legacy_accounts_db=pick("legacy_accounts_db", Path),
            legacy_accounts_key=pick("legacy_accounts_key", Path),
            phone_dir=pick("phone_dir", Path),
""",
    ),
    (
        """            settings.legacy_accounts_db = settings.root / "data" / "accounts.db"
            settings.legacy_accounts_key = settings.root / "data" / "master.key"

        for key, value in overrides.items():
""",
        """            settings.legacy_accounts_db = settings.root / "data" / "accounts.db"
            settings.legacy_accounts_key = settings.root / "data" / "master.key"
            settings.phone_dir = settings.root / "data" / "phone"

        for key, value in overrides.items():
""",
    ),
    (
        """                settings.legacy_accounts_db = settings.root / "data" / "accounts.db"
                settings.legacy_accounts_key = settings.root / "data" / "master.key"
                continue
""",
        """                settings.legacy_accounts_db = settings.root / "data" / "accounts.db"
                settings.legacy_accounts_key = settings.root / "data" / "master.key"
                settings.phone_dir = settings.root / "data" / "phone"
                continue
""",
    ),
    (
        """    # How often the background refresher re-reads a signed-in student's
""",
        """    # How often the linked phone is read while the service is up.  A
    # phone is not like the other sources: a message in a group chat is
    # a question being asked now, and the point of linking a phone is
    # that PUPA hears about it while the conversation is going on.
    phone_poll_seconds: int = 8
    # How often the background refresher re-reads a signed-in student's
""",
    ),
    (
        """            connector_refresh_seconds=pick("connector_refresh_seconds", int),
""",
        """            connector_refresh_seconds=pick("connector_refresh_seconds", int),
            phone_poll_seconds=pick("phone_poll_seconds", int),
""",
    ),
)

API_ACCOUNTS = ROOT / "campus_pu" / "api" / "accounts.py"

API_ACCOUNTS_EDITS = (
    (
        """            status[name] = entry
        return status
""",
        """            status[name] = entry
        # The linked phone is a connection too, and the panel has to say
        # so: "your phone is not connected" while the phone is sitting
        # there linked is a lie.  It is reported after the doors above,
        # because it is not one of them -- it is the phone the student
        # already has, and it belongs to one account.
        phone = store.connector_for(user, "phone")
        if phone:
            phone_extra = phone.get("extra") or {}
            status["phone"] = {
                "connected": True,
                "account": phone.get("account", ""),
                "connected_at": phone.get("connected_at", ""),
                "hint": "your phone is linked",
                "state": str(phone_extra.get("state", "") or ""),
            }
        return status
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
    apply(CONFIG, CONFIG_EDITS, "config.py")
    apply(API_ACCOUNTS, API_ACCOUNTS_EDITS, "api/accounts.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
