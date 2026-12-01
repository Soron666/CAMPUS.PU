"""The migration runs before anything reads the accounts.

The Gemini key the student pasted comes with the accounts, and the
model is chosen from that key -- so the accounts have to be in the
shared place **before** the provider is picked.  The service started
with the offline answerer while the key sat, encrypted and unread, in
the file it had just been moved into.

So the migration is one function, called before the provider is
chosen, and the store opens it only once.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")
ACCOUNTS = ROOT / "campus_pu" / "accounts.py"
APP = ROOT / "campus_pu" / "api" / "app.py"
API = ROOT / "campus_pu" / "api" / "accounts.py"

ACCOUNTS_EDITS: list[tuple[str, str]] = [
    (
        '''class User:
''',
        '''def migrate_to_shared_place(settings: Any) -> dict[str, int]:
    """Bring an older copy's accounts, connections and key into the shared place.

    The Gemini key the student pasted comes with the accounts, and the
    model is chosen from that key -- so this has to happen **before**
    the provider is picked.  The service started with the offline
    answerer while the key sat, encrypted and unread, in the file it
    had just been moved into.
    """

    from .llm_settings import migrate_saved_key

    shared_db = Path(str(getattr(settings, "accounts_db", "")))
    shared_key = Path(str(getattr(settings, "accounts_key", "")))
    legacy_db = Path(str(getattr(settings, "legacy_accounts_db", "")))
    legacy_key = Path(str(getattr(settings, "legacy_accounts_key", "")))
    moved: dict[str, int] = {}
    store = AccountStore(shared_db, master_key=shared_key)
    try:
        moved = migrate_accounts(store, legacy_db, legacy_key)
    finally:
        store.close()
    try:
        if migrate_saved_key(settings, legacy_db.parent / "llm.json", legacy_key):
            moved["gemini_key"] = 1
    except Exception:  # noqa: BLE001 - a key that cannot be moved is a key that is gone
        pass
    return moved


@dataclass
class User:
''',
    ),
    (
        '''@dataclass
def migrate_to_shared_place''',
        '''def migrate_to_shared_place''',
    ),
]

APP_EDITS: list[tuple[str, str]] = [
    (
        '''    # A Gemini key pasted into the page on an earlier run.
    from .. import llm_settings

    llm_settings.apply(settings)
''',
        '''    # The accounts of an older copy of CAMPUS.PU are brought into the
    # shared place first: the Gemini key the student pasted comes with
    # them, and the model is chosen from that key.
    try:
        from ..accounts import migrate_to_shared_place

        migrate_to_shared_place(settings)
    except Exception:  # noqa: BLE001 - a migration must not stop the service
        pass

    # A Gemini key pasted into the page on an earlier run.
    from .. import llm_settings

    llm_settings.apply(settings)
''',
    ),
]

API_EDITS: list[tuple[str, str]] = [
    (
        '''                # An older copy of CAMPUS.PU kept its accounts in its
                # own folder, so a student who connected Google in one
                # copy and opened another found the connection gone.
                # The accounts are in one place on the machine now, and
                # the old ones are brought there -- once.
                try:
                    migrate_accounts(
                        self._store,
                        Path(self.settings.legacy_accounts_db),
                        Path(self.settings.legacy_accounts_key),
                    )
                except Exception:  # noqa: BLE001 - a migration must not stop the service
                    pass
                try:
                    migrate_saved_key(
                        self.settings,
                        Path(self.settings.legacy_accounts_db).parent / "llm.json",
                        Path(self.settings.legacy_accounts_key),
                    )
                except Exception:  # noqa: BLE001
                    pass
''',
        '''                # An older copy of CAMPUS.PU kept its accounts in its
                # own folder, so a student who connected Google in one
                # copy and opened another found the connection gone.
                # The accounts are in one place on the machine now, and
                # the old ones are brought there -- once, before the
                # service starts, so that the key comes with them.
                try:
                    migrate_accounts(
                        self._store,
                        Path(self.settings.legacy_accounts_db),
                        Path(self.settings.legacy_accounts_key),
                    )
                except Exception:  # noqa: BLE001 - a migration must not stop the service
                    pass
''',
    ),
    (
        '''from ..llm_settings import migrate_saved_key
''',
        '''''',
    ),
]


def patch(path: pathlib.Path, edits: list[tuple[str, str]], marker: str) -> bool:
    raw = path.read_bytes()
    crlf = raw.count(b"\r\n") > raw.count(b"\n") / 2
    text = raw.decode("utf-8").replace("\r\n", "\n")
    if marker in text:
        print(f"{path.name}: already patched")
        return True
    for old, new in edits:
        if old not in text:
            print(f"{path.name}: NOT FOUND -- {old.splitlines()[0][:70]}")
            return False
        text = text.replace(old, new, 1)
    out = text.replace("\n", "\r\n") if crlf else text
    path.write_bytes(out.encode("utf-8"))
    print(f"{path.name}: patched ({len(edits)} edits)")
    return True


def main() -> int:
    ok = patch(ACCOUNTS, ACCOUNTS_EDITS, "def migrate_to_shared_place(")
    ok = patch(APP, APP_EDITS, "migrate_to_shared_place(settings)") and ok
    ok = patch(API, API_EDITS, "migrate_saved_key(") and ok
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
