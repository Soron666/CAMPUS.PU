"""The account lives in one place on the machine, and every copy sees it.

The student connected Google in one copy of CAMPUS.PU and opened
another one, and the connection was gone -- so they connected it again.
Seven copies, seven account databases, and the same student connecting
the same services over and over.

The accounts are now in **one place on the machine**, shared by every
copy:

* the account, its **connections**, its conversations and its records
  are one file, in ``%LOCALAPPDATA%\\CAMPUS.PU`` (or
  ``~/.local/share/campus-pu``), which is not inside any project -- a
  copy that is moved, copied or thrown away must not take the
  student's own account with it;
* the master key that encrypts the secrets lives beside it, so the
  connections can still be read;
* the Gemini key the student pasted lives beside it too, so it is
  pasted once and not once per copy;
* and the accounts of an **older** copy are brought there when it
  starts: the accounts, the connections (the newest of each service
  wins), the conversations and the records.

Nothing is taken away.  The old file stays where it is, and the next
copy that starts brings whatever is left of it.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")
CONFIG = ROOT / "campus_pu" / "config.py"
ACCOUNTS = ROOT / "campus_pu" / "accounts.py"
LLM_SETTINGS = ROOT / "campus_pu" / "llm_settings.py"
API = ROOT / "campus_pu" / "api" / "accounts.py"

CONFIG_EDITS: list[tuple[str, str]] = [
    (
        '''PACKAGE_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_ROOT.parent

_ENV_PREFIX = "CAMPUS_PU_"
''',
        '''PACKAGE_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_ROOT.parent

_ENV_PREFIX = "CAMPUS_PU_"


def shared_accounts_dir() -> Path:
    """Where the student accounts live, for every copy on this machine.

    The student has a lot of copies of CAMPUS.PU, and a connection is
    worth nothing when it is only in one of them: "I have to connect it
    every time" is what a per-copy accounts database makes a student
    say.  So the accounts -- the account, its connections, its
    conversations, its records and the key it is encrypted with -- live
    in one place on the machine, and every copy reads and writes that
    place.

    The place is deliberately **not** inside a project.  A copy that is
    moved, copied or thrown away must not take the student's own
    account with it, and a copy that is unpacked over another must not
    overwrite it.

    It can be moved with ``CAMPUS_PU_ACCOUNTS_DIR``.
    """

    override = os.environ.get("CAMPUS_PU_ACCOUNTS_DIR")
    if override:
        return Path(override).expanduser()
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or str(
            Path.home() / "AppData" / "Local"
        )
        return Path(base) / "CAMPUS.PU"
    return Path.home() / ".local" / "share" / "campus-pu"
''',
    ),
    (
        '''    #: The student accounts, in one SQLite file.  It lives beside the
    #: corpus rather than inside it: the corpus is the university's
    #: public material, the accounts are the students' own, and mixing
    #: the two would put one person's record where another's project
    #: might sweep it up.
    accounts_db: Path = PROJECT_ROOT / "data" / "accounts.db"
    #: The key that encrypts the SIMS passwords.  It is created on first
    #: use with restrictive permissions and it never leaves the machine.
    accounts_key: Path = PROJECT_ROOT / "data" / "master.key"
''',
        '''    #: The student accounts, in one SQLite file, in one place on this
    #: machine -- shared by every copy of CAMPUS.PU, so a connection
    #: the student made once is a connection they keep.  It lives
    #: outside the project rather than beside the corpus: the corpus is
    #: the university's public material, the accounts are the
    #: students' own, and mixing the two would put one person's record
    #: where another's project might sweep it up.
    accounts_db: Path = shared_accounts_dir() / "accounts.db"
    #: The key that encrypts the SIMS passwords.  It is created on first
    #: use with restrictive permissions and it never leaves the machine.
    accounts_key: Path = shared_accounts_dir() / "master.key"
    #: Where the accounts of an **older** copy of CAMPUS.PU live, so
    #: that they can be brought into the shared place once, with their
    #: connections.  Nothing is ever taken away from here.
    legacy_accounts_db: Path = PROJECT_ROOT / "data" / "accounts.db"
    legacy_accounts_key: Path = PROJECT_ROOT / "data" / "master.key"
''',
    ),
    (
        '''        for path in (
            self.corpus_dir,
            self.index_dir,
            self.cache_dir,
            self.accounts_db.parent,
            self.accounts_key.parent,
        ):
''',
        '''        for path in (
            self.corpus_dir,
            self.index_dir,
            self.cache_dir,
            self.accounts_db.parent,
            self.accounts_key.parent,
            self.legacy_accounts_db.parent,
            self.legacy_accounts_key.parent,
        ):
''',
    ),
    (
        '''            accounts_db=pick("accounts_db", Path),
            accounts_key=pick("accounts_key", Path),
''',
        '''            accounts_db=pick("accounts_db", Path),
            accounts_key=pick("accounts_key", Path),
            legacy_accounts_db=pick("legacy_accounts_db", Path),
            legacy_accounts_key=pick("legacy_accounts_key", Path),
''',
    ),
    (
        '''            settings.cache_dir = settings.root / ".cache"
            settings.accounts_db = settings.root / "data" / "accounts.db"
            settings.accounts_key = settings.root / "data" / "master.key"

        for key, value in overrides.items():
''',
        '''            settings.cache_dir = settings.root / ".cache"
            settings.legacy_accounts_db = settings.root / "data" / "accounts.db"
            settings.legacy_accounts_key = settings.root / "data" / "master.key"

        for key, value in overrides.items():
''',
    ),
    (
        '''                settings.cache_dir = settings.root / ".cache"
                settings.accounts_db = settings.root / "data" / "accounts.db"
                settings.accounts_key = settings.root / "data" / "master.key"
                continue
''',
        '''                settings.cache_dir = settings.root / ".cache"
                settings.legacy_accounts_db = settings.root / "data" / "accounts.db"
                settings.legacy_accounts_key = settings.root / "data" / "master.key"
                continue
''',
    ),
]

ACCOUNTS_EDITS: list[tuple[str, str]] = [
    (
        '''class User:
''',
        '''def migrate_accounts(
    store: "AccountStore",
    legacy_db: Path,
    legacy_key: Path,
) -> dict[str, int]:
    """Bring the accounts of an older copy into the shared place.

    A student who connected Google in one copy of CAMPUS.PU and then
    opened another one found the connection gone, and connected it
    again.  The accounts are in one place on the machine now, and this
    is what brings the old ones there: the accounts themselves, the
    connections (the newest of each service wins), the conversations
    and the records.

    Nothing is taken away: the old file stays where it is, and the next
    copy that starts brings whatever is left of it.
    """

    moved = {"users": 0, "connectors": 0, "conversations": 0, "records": 0}
    legacy_db = Path(legacy_db)
    if not legacy_db.exists():
        return moved
    try:
        if legacy_db.resolve() == store.path.resolve():
            return moved
    except OSError:  # pragma: no cover - a path that cannot be resolved
        pass

    legacy_master: bytes | None = None
    legacy_key = Path(legacy_key)
    if legacy_key.exists():
        try:
            legacy_master = secret_box.load_or_create_master_key(legacy_key)
        except Exception:  # noqa: BLE001 - a key that cannot be read is a key that is gone
            legacy_master = None

    legacy = sqlite3.connect(f"file:{legacy_db}?mode=ro", uri=True)
    legacy.row_factory = sqlite3.Row
    try:
        people = legacy.execute(
            "SELECT id, name, email, password, created_at, last_login_at FROM users"
        ).fetchall()
        for person in people:
            email = str(person["email"] or "").strip().lower()
            existing = store._connection.execute(
                "SELECT id FROM users WHERE email = ?", (email,)
            ).fetchone()
            if existing is None:
                cursor = store._connection.execute(
                    "INSERT INTO users (name, email, password, created_at, last_login_at)"
                    " VALUES (?, ?, ?, ?, ?)",
                    (
                        person["name"],
                        email,
                        person["password"],
                        person["created_at"],
                        person["last_login_at"],
                    ),
                )
                user_id = int(cursor.lastrowid or 0)
                moved["users"] += 1
            else:
                user_id = int(existing["id"])

            for connector in legacy.execute(
                "SELECT name, secret, account, extra, connected_at FROM connectors"
                " WHERE user_id = ?",
                (person["id"],),
            ).fetchall():
                current = store._connection.execute(
                    "SELECT connected_at FROM connectors WHERE user_id = ? AND name = ?",
                    (user_id, connector["name"]),
                ).fetchone()
                if current is not None and str(current["connected_at"] or "") >= str(
                    connector["connected_at"] or ""
                ):
                    # The shared copy was connected more recently.
                    continue
                secret = ""
                if connector["secret"] and legacy_master is not None:
                    try:
                        plain = secret_box.decrypt(
                            str(connector["secret"]), legacy_master
                        )
                    except ValueError:
                        plain = ""
                    if plain:
                        secret = secret_box.encrypt(plain, store._master)
                store._connection.execute(
                    "INSERT INTO connectors (user_id, name, secret, account, extra,"
                    " connected_at) VALUES (?, ?, ?, ?, ?, ?)"
                    " ON CONFLICT(user_id, name) DO UPDATE SET"
                    " secret = excluded.secret, account = excluded.account,"
                    " extra = excluded.extra, connected_at = excluded.connected_at",
                    (
                        user_id,
                        connector["name"],
                        secret,
                        connector["account"],
                        connector["extra"],
                        connector["connected_at"],
                    ),
                )
                moved["connectors"] += 1

            for conversation in legacy.execute(
                "SELECT session_id, title, payload, created_at, updated_at"
                " FROM conversations WHERE user_id = ?",
                (person["id"],),
            ).fetchall():
                cursor = store._connection.execute(
                    "INSERT OR IGNORE INTO conversations (user_id, session_id, title,"
                    " payload, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        user_id,
                        conversation["session_id"],
                        conversation["title"],
                        conversation["payload"],
                        conversation["created_at"],
                        conversation["updated_at"],
                    ),
                )
                moved["conversations"] += max(0, cursor.rowcount or 0)

            for record in legacy.execute(
                "SELECT key, payload, fetched_at FROM records WHERE user_id = ?",
                (person["id"],),
            ).fetchall():
                cursor = store._connection.execute(
                    "INSERT OR IGNORE INTO records (user_id, key, payload, fetched_at)"
                    " VALUES (?, ?, ?, ?)",
                    (user_id, record["key"], record["payload"], record["fetched_at"]),
                )
                moved["records"] += max(0, cursor.rowcount or 0)
        store._connection.commit()
    finally:
        legacy.close()
    return moved


class User:
''',
    ),
]

LLM_EDITS: list[tuple[str, str]] = [
    (
        '''def normalize_key(raw: str) -> str:
''',
        '''def migrate_saved_key(
    settings: Any,
    legacy_path: Path,
    legacy_key: Path,
) -> bool:
    """Bring the Gemini key of an older copy into the shared place.

    The key is encrypted with the master key, and the master key moves
    with the accounts -- so the key is read with the **old** master key
    and written again with the new one.  A student who pasted the key
    once should not have to paste it again for every copy.
    """

    legacy_path = Path(legacy_path)
    target = _path(settings)
    if not legacy_path.exists():
        return False
    try:
        if legacy_path.resolve() == target.resolve():
            return False
    except OSError:  # pragma: no cover
        pass
    try:
        data = json.loads(legacy_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, json.JSONDecodeError):
        return False
    stored = str(data.get("gemini_key", "") or "")
    if not stored:
        return False
    if not target.exists():
        # The old file moves as it is, with the old key beside it --
        # but the key that reads it must be the one in the new place.
        pass
    plain = ""
    old_master = None
    legacy_key = Path(legacy_key)
    if legacy_key.exists():
        try:
            old_master = load_or_create_master_key(legacy_key)
        except Exception:  # noqa: BLE001
            old_master = None
    if old_master is not None:
        try:
            plain = decrypt(stored, old_master)
        except ValueError:
            plain = ""
    if not plain:
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {"gemini_key": encrypt(plain, _master(settings))}
    target.write_text(json.dumps(payload), encoding="utf-8")
    try:
        os.chmod(target, 0o600)
    except OSError:  # pragma: no cover
        pass
    return True


def normalize_key(raw: str) -> str:
''',
    ),
]

API_EDITS: list[tuple[str, str]] = [
    (
        '''            if self._store is None:
                self._store = AccountStore(
                    Path(self.settings.accounts_db),
                    master_key=Path(self.settings.accounts_key),
                )
            return self._store
''',
        '''            if self._store is None:
                self._store = AccountStore(
                    Path(self.settings.accounts_db),
                    master_key=Path(self.settings.accounts_key),
                )
                # An older copy of CAMPUS.PU kept its accounts in its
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
            return self._store
''',
    ),
    (
        '''from ..accounts import (
    SESSION_COOKIE,
    AccountStore,
    User,
    clear_session_cookie,
    read_session_cookie,
)
''',
        '''from ..accounts import (
    SESSION_COOKIE,
    AccountStore,
    User,
    clear_session_cookie,
    migrate_accounts,
    read_session_cookie,
)
''',
    ),
    (
        '''from ..config import Settings
''',
        '''from ..config import Settings
from ..llm_settings import migrate_saved_key
''',
    ),
]


def patch(path: pathlib.Path, edits: list[tuple[str, str]], marker: str) -> bool:
    """Apply the edits to one file, keeping the endings it already had."""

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
    ok = patch(CONFIG, CONFIG_EDITS, "def shared_accounts_dir(")
    ok = patch(ACCOUNTS, ACCOUNTS_EDITS, "def migrate_accounts(") and ok
    ok = patch(LLM_SETTINGS, LLM_EDITS, "def migrate_saved_key(") and ok
    ok = patch(API, API_EDITS, "migrate_accounts(") and ok
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
