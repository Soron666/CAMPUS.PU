"""Accounts: one student, one identity, one set of records.

CAMPUS.PU was a single-user tool: it knew "Soron" and it answered from
the university's public documents.  A personal assistant is a different
thing.  It has to know *who is asking*, and the answer it gives has to
belong to that person and to nobody else.

So this module holds:

* a **user** -- a name, an email, a password of their own choosing, and
  the connectors they have authorised;
* a **session** -- an opaque token in an HttpOnly cookie, stored as a
  hash so that a copy of the database is not a copy of the sessions;
* **credentials per connector**, encrypted at rest (see
  :mod:`campus_pu.secrets`), so that one student's SIMS password is
  never visible to another account, to a log, or to the interface.

The scoping rule is simple and it is enforced here rather than left to
each caller: every read of a personal record goes through
:meth:`AccountStore.connector_for`, which returns the credentials of
the signed-in user and nothing else.  There is no API in this project
that takes a student id and returns that student's records.
"""

from __future__ import annotations

import functools
import hashlib
import hmac
import os
import secrets
import sqlite3
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

from . import secrets as secret_box

#: How long a session lasts.  A student on a laptop, not a bank.
SESSION_DAYS = 30

#: PBKDF2 rounds.  Slow on purpose: this is the one place where the
#: project spends CPU deliberately.
PBKDF2_ROUNDS = 240_000

SESSION_COOKIE = "campus_pu_session"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds")


def hash_password(password: str, *, salt: bytes | None = None) -> str:
    """Hash a password with PBKDF2-HMAC-SHA256."""

    if not password or len(password) < 8:
        raise ValueError("the password must be at least 8 characters")
    salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ROUNDS)
    return f"pbkdf2_sha256${PBKDF2_ROUNDS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """Check a password against a stored hash, in constant time."""

    try:
        algorithm, rounds, salt_hex, digest_hex = stored.split("$")
    except ValueError:
        return False
    if algorithm != "pbkdf2_sha256":
        return False
    try:
        expected = bytes.fromhex(digest_hex)
        digest = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt_hex),
            int(rounds),
        )
    except ValueError:
        return False
    return hmac.compare_digest(digest, expected)


def _serialised(method):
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


def migrate_accounts(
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

    moved = {"users": 0, "connectors": 0, "conversations": 0, "records": 0, "sessions": 0}
    legacy_db = Path(legacy_db)
    # With the data folder moved (the test suite), the project's own old
    # accounts are a real student's and are left unread.
    installed = Path(__file__).resolve().parent.parent / "data"
    if os.environ.get("CAMPUS_PU_DATA_DIR") and legacy_db.resolve().parent == installed:
        return moved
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
        # An older copy's database may not have every table: one of
        # them was made before the chats were kept in the account.  So
        # the tables are asked about first, and what is not there is
        # simply not moved.
        tables = {
            str(row["name"])
            for row in legacy.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
        people = (
            legacy.execute(
                "SELECT id, name, email, password, created_at, last_login_at"
                " FROM users"
            ).fetchall()
            if "users" in tables
            else []
        )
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

            for connector in (
                legacy.execute(
                    "SELECT name, secret, account, extra, connected_at FROM connectors"
                    " WHERE user_id = ?",
                    (person["id"],),
                ).fetchall()
                if "connectors" in tables
                else []
            ):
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

            for conversation in (
                legacy.execute(
                    "SELECT session_id, title, payload, created_at, updated_at"
                    " FROM conversations WHERE user_id = ?",
                    (person["id"],),
                ).fetchall()
                if "conversations" in tables
                else []
            ):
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

            for record in (
                legacy.execute(
                    "SELECT key, payload, fetched_at FROM records WHERE user_id = ?",
                    (person["id"],),
                ).fetchall()
                if "records" in tables
                else []
            ):
                cursor = store._connection.execute(
                    "INSERT OR IGNORE INTO records (user_id, key, payload, fetched_at)"
                    " VALUES (?, ?, ?, ?)",
                    (user_id, record["key"], record["payload"], record["fetched_at"]),
                )
                moved["records"] += max(0, cursor.rowcount or 0)

            # The sessions too, so that the student who is signed in
            # now is still signed in after the accounts have moved.
            for session in (
                legacy.execute(
                    "SELECT token_hash, created_at, expires_at FROM sessions"
                    " WHERE user_id = ?",
                    (person["id"],),
                ).fetchall()
                if "sessions" in tables
                else []
            ):
                store._connection.execute(
                    "INSERT OR IGNORE INTO sessions (token_hash, user_id, created_at,"
                    " expires_at) VALUES (?, ?, ?, ?)",
                    (
                        session["token_hash"],
                        user_id,
                        session["created_at"],
                        session["expires_at"],
                    ),
                )
                moved["sessions"] += 1
        store._connection.commit()
    finally:
        legacy.close()
    return moved


def migrate_to_shared_place(settings: Any) -> dict[str, int]:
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
    """One account."""

    id: int
    name: str
    email: str
    created_at: str = ""
    last_login_at: str = ""
    #: connector name -> {"secret": encrypted, "hint": masked, "extra": {...}}
    connectors: dict[str, dict[str, Any]] = field(default_factory=dict)

    def public(self) -> dict[str, Any]:
        """What the interface is allowed to see.

        No secret, no hint of a password, no hint of a token.
        """

        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "created_at": self.created_at,
            "last_login_at": self.last_login_at,
            "connectors": {
                name: {
                    "connected": True,
                    "account": data.get("account", ""),
                    "connected_at": data.get("connected_at", ""),
                }
                for name, data in self.connectors.items()
            },
        }


class AccountStore:
    """The account database.

    SQLite, because it is in the standard library and because it is one
    file a student can copy or delete.
    """

    def __init__(self, path: Path, *, master_key: Path | None = None) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._master_path = Path(master_key) if master_key else self.path.with_name("master.key")
        self._master = secret_box.load_or_create_master_key(self._master_path)
        self._lock = threading.RLock()
        self._connection = sqlite3.connect(str(self.path), check_same_thread=False)
        self._connection.row_factory = sqlite3.Row
        self._create_schema()

    # -- schema ---------------------------------------------------------

    @_serialised
    def _create_schema(self) -> None:
        self._connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                name         TEXT NOT NULL,
                email        TEXT NOT NULL UNIQUE,
                password     TEXT NOT NULL,
                created_at   TEXT NOT NULL,
                last_login_at TEXT NOT NULL DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS connectors (
                user_id      INTEGER NOT NULL,
                name         TEXT NOT NULL,
                secret       TEXT NOT NULL DEFAULT '',
                account      TEXT NOT NULL DEFAULT '',
                extra        TEXT NOT NULL DEFAULT '{}',
                connected_at TEXT NOT NULL DEFAULT '',
                PRIMARY KEY (user_id, name)
            );

            CREATE TABLE IF NOT EXISTS sessions (
                token_hash  TEXT PRIMARY KEY,
                user_id     INTEGER NOT NULL,
                created_at  TEXT NOT NULL,
                expires_at  TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS records (
                user_id     INTEGER NOT NULL,
                key         TEXT NOT NULL,
                payload     TEXT NOT NULL,
                fetched_at  TEXT NOT NULL,
                PRIMARY KEY (user_id, key)
            );

            CREATE TABLE IF NOT EXISTS conversations (
                user_id     INTEGER NOT NULL,
                session_id  TEXT NOT NULL,
                title       TEXT NOT NULL DEFAULT '',
                payload     TEXT NOT NULL DEFAULT '[]',
                created_at  TEXT NOT NULL,
                updated_at  TEXT NOT NULL,
                PRIMARY KEY (user_id, session_id)
            );
            """
        )
        self._connection.commit()

    @_serialised
    def close(self) -> None:
        self._connection.close()

    # -- users -----------------------------------------------------------

    @_serialised
    def create_user(
        self,
        *,
        name: str,
        email: str,
        password: str,
    ) -> User:
        name = (name or "").strip()
        email = (email or "").strip().lower()
        if not name:
            raise ValueError("a name is required")
        if "@" not in email or "." not in email.split("@")[-1]:
            raise ValueError("that does not look like an email address")
        stored = hash_password(password)
        try:
            cursor = self._connection.execute(
                "INSERT INTO users (name, email, password, created_at, last_login_at)"
                " VALUES (?, ?, ?, ?, '')",
                (name, email, stored, _iso(_now())),
            )
        except sqlite3.IntegrityError as error:
            raise ValueError("there is already an account with that email address") from error
        self._connection.commit()
        return User(
            id=int(cursor.lastrowid),
            name=name,
            email=email,
            created_at=_iso(_now()),
        )

    @_serialised
    def get_user(self, user_id: int) -> User | None:
        row = self._connection.execute(
            "SELECT * FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        return None if row is None else self._row_to_user(row)

    @_serialised
    def get_user_by_email(self, email: str) -> User | None:
        row = self._connection.execute(
            "SELECT * FROM users WHERE email = ?", ((email or "").strip().lower(),)
        ).fetchone()
        return None if row is None else self._row_to_user(row)

    @_serialised
    def list_users(self) -> list[User]:
        """Every account, oldest first.

        The refresher needs this: it goes over the accounts that have
        connectors and re-reads their records, and it must do so for each
        of them without being told who they are.
        """

        rows = self._connection.execute("SELECT id FROM users ORDER BY id").fetchall()
        users: list[User] = []
        for row in rows:
            user = self.get_user(int(row["id"]))
            if user is not None:
                users.append(user)
        return users

    @_serialised
    def owner_id(self) -> int:
        """The account that was here first.

        It looks after the machine: it is the only one that may add a
        student, switch to one or remove one.  No table is needed to
        say so -- the oldest account is the owner.
        """

        row = self._connection.execute(
            "SELECT id FROM users ORDER BY id ASC LIMIT 1"
        ).fetchone()
        return int(row["id"]) if row else 0

    @_serialised
    def remove_user(self, user_id: int) -> bool:
        """Forget an account and everything it kept.

        The connectors, the records, the conversations and the sessions
        go with it: a student who is taken off the machine leaves
        nothing of their SIMS password behind.
        """

        row = self._connection.execute(
            "SELECT id FROM users WHERE id = ?", (int(user_id),)
        ).fetchone()
        if not row:
            return False
        for table in ("connectors", "records", "sessions", "conversations"):
            self._connection.execute(
                f"DELETE FROM {table} WHERE user_id = ?", (int(user_id),)
            )
        self._connection.execute("DELETE FROM users WHERE id = ?", (int(user_id),))
        self._connection.commit()
        return True

    @_serialised
    def user_for_whatsapp_number(self, phone_number_id: str) -> User | None:
        """The account a WhatsApp message belongs to.

        Meta's webhook carries the phone number id the message arrived
        on, and the student configured that same id when they connected
        WhatsApp.  Matching the two is what turns an anonymous stream of
        messages into a personal record: without it the messages belong
        to nobody, and a message that belongs to nobody cannot be shown
        to the student who is asking about their own group.
        """

        import json

        wanted = (phone_number_id or "").strip()
        if not wanted:
            return None
        rows = self._connection.execute(
            "SELECT user_id, extra FROM connectors WHERE name = 'whatsapp'"
        ).fetchall()
        for row in rows:
            try:
                extra = json.loads(row["extra"] or "{}")
            except ValueError:
                continue
            if str(extra.get("phone_number_id", "")).strip() == wanted:
                return self.get_user(int(row["user_id"]))
        return None

    @_serialised
    def authenticate(self, email: str, password: str) -> User:
        """Check a sign-in.  The error never says which half was wrong."""

        user = self.get_user_by_email(email)
        stored = None
        if user is not None:
            row = self._connection.execute(
                "SELECT password FROM users WHERE id = ?", (user.id,)
            ).fetchone()
            stored = row["password"] if row else ""
        # Always run the hash, so that a wrong email and a wrong
        # password take the same time.
        ok = verify_password(password or "", stored or "x" * 40)
        if user is None or not ok:
            raise ValueError("that email address and password do not match an account")
        stamp = _iso(_now())
        self._connection.execute(
            "UPDATE users SET last_login_at = ? WHERE id = ?", (stamp, user.id)
        )
        self._connection.commit()
        user.last_login_at = stamp
        return user

    @_serialised
    def _row_to_user(self, row: sqlite3.Row) -> User:
        connectors: dict[str, dict[str, Any]] = {}
        for connector in self._connection.execute(
            "SELECT name, secret, account, extra, connected_at FROM connectors WHERE user_id = ?",
            (row["id"],),
        ):
            import json

            try:
                extra = json.loads(connector["extra"] or "{}")
            except ValueError:
                extra = {}
            connectors[connector["name"]] = {
                "secret": connector["secret"],
                "account": connector["account"],
                "extra": extra,
                "connected_at": connector["connected_at"],
            }
        return User(
            id=int(row["id"]),
            name=row["name"],
            email=row["email"],
            created_at=row["created_at"],
            last_login_at=row["last_login_at"],
            connectors=connectors,
        )

    # -- connectors ------------------------------------------------------

    @_serialised
    def connect(
        self,
        user: User,
        name: str,
        *,
        secret: str = "",
        account: str = "",
        extra: dict[str, Any] | None = None,
    ) -> None:
        """Record that a user has authorised a connector."""

        import json

        encrypted = secret_box.encrypt(secret, self._master) if secret else ""
        self._connection.execute(
            "INSERT INTO connectors (user_id, name, secret, account, extra, connected_at)"
            " VALUES (?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(user_id, name) DO UPDATE SET"
            " secret = excluded.secret, account = excluded.account,"
            " extra = excluded.extra, connected_at = excluded.connected_at",
            (
                user.id,
                name,
                encrypted,
                account,
                json.dumps(extra or {}),
                _iso(_now()),
            ),
        )
        self._connection.commit()

    @_serialised
    def connector_slots(self, user: User, name: str) -> list[str]:
        """The names this user's connections under this name are stored under.

        A Google Classroom connection is one of several: a student can
        have the Gmail of their own course and the Gmail of a group
        they sit in, and both are classrooms worth answering from.

        The first connection keeps the plain name and the rest are the
        name with a number on it -- ``google``, ``google:2``,
        ``google:3`` -- so the connection that was there first is not
        moved and the new ones sit beside it.  Nothing is rewritten and
        no table is added, which is why the account that is already on
        this machine keeps working.
        """

        rows = self._connection.execute(
            "SELECT name FROM connectors WHERE user_id = ? AND (name = ? OR name LIKE ?)",
            (user.id, name, name + ":%"),
        ).fetchall()
        numbered: list[tuple[int, str]] = []
        for row in rows:
            slot = str(row["name"])
            if slot == name:
                numbered.append((0, slot))
                continue
            tail = slot[len(name) + 1 :]
            if tail.isdigit():
                numbered.append((int(tail), slot))
        numbered.sort()
        return [slot for _number, slot in numbered]

    @_serialised
    def next_connector_slot(self, user: User, name: str) -> str:
        """The name the next connection under this name would be stored under.

        It is **not** created.  A connection that is not made is not a
        connection, and an empty row would be a connection the panel
        would offer to remove.
        """

        taken = set(self.connector_slots(user, name))
        slot = name
        number = 2
        while slot in taken:
            slot = "%s:%d" % (name, number)
            number += 1
        return slot

    @_serialised
    def connect_as(
        self,
        user: User,
        name: str,
        *,
        secret: str = "",
        account: str = "",
        extra: dict[str, Any] | None = None,
    ) -> str:
        """Store **one more** connection under this name, and say its name.

        The connection that was there first keeps the plain name and
        the new one is numbered, so nothing that is already stored is
        moved or rewritten.
        """

        slot = self.next_connector_slot(user, name)
        self.connect(user, slot, secret=secret, account=account, extra=extra)
        return slot

    @_serialised
    def set_connector_extra(self, user: User, name: str, extra: dict[str, Any]) -> None:
        """Change what is kept beside a connector, and nothing else.

        The secret and the day it was connected are not touched: this is
        for what was **read** -- when it was last read, how much came
        back, and what went wrong when it did not -- and not for the
        connection itself.
        """

        import json

        current = self.connector_for(user, name)
        if current is None:
            return
        merged = dict(current.get("extra") or {})
        merged.update(extra)
        self._connection.execute(
            "UPDATE connectors SET extra = ? WHERE user_id = ? AND name = ?",
            (json.dumps(merged), user.id, name),
        )
        self._connection.commit()

    @_serialised
    def disconnect(self, user: User, name: str) -> None:
        self._connection.execute(
            "DELETE FROM connectors WHERE user_id = ? AND name = ?", (user.id, name)
        )
        self._connection.commit()

    @_serialised
    def connector_for(self, user: User, name: str) -> dict[str, Any] | None:
        """The credentials of *this* user for *this* connector.

        This is the only way a personal record is reached, and it takes
        the signed-in user, so a connector can never be pointed at
        somebody else's account.
        """

        row = self._connection.execute(
            "SELECT secret, account, extra, connected_at FROM connectors"
            " WHERE user_id = ? AND name = ?",
            (user.id, name),
        ).fetchone()
        if row is None:
            return None
        import json

        try:
            extra = json.loads(row["extra"] or "{}")
        except ValueError:
            extra = {}
        secret = ""
        if row["secret"]:
            try:
                secret = secret_box.decrypt(row["secret"], self._master)
            except ValueError:
                secret = ""
        return {
            "secret": secret,
            "account": row["account"],
            "extra": extra,
            "connected_at": row["connected_at"],
        }

    def connector_names(self, user: User) -> list[str]:
        return sorted(user.connectors.keys())

    # -- the linked phone -------------------------------------------------

    #: The name a linked phone is recorded under.  It is not a door the
    #: student authorises -- it is the phone they already have -- but it
    #: is recorded the same way, because that is what makes the link
    #: belong to an account rather than to a copy of the project.
    PHONE_CONNECTOR = "phone"

    @_serialised
    def link_phone(
        self,
        user: User,
        account: str = "",
        extra: dict[str, Any] | None = None,
    ) -> None:
        """Record that this account has its own phone linked to it.

        The phone is not a credential, so no secret is kept.  What is
        kept is the fact that *this* account owns the phone, and that is
        what says whose messages the ones on it are.
        """

        self.connect(user, self.PHONE_CONNECTOR, account=account, extra=extra)

    @_serialised
    def unlink_phone(self, user: User) -> None:
        """Give the phone back: this account no longer owns it."""

        self.disconnect(user, self.PHONE_CONNECTOR)

    @_serialised
    def most_recent_user(self) -> User | None:
        """The account that signed in last.

        It is the one a phone on this machine belongs to when nobody has
        claimed it: one machine, one phone, one account.  The sign-in
        time is what says who has been using the service.
        """

        row = self._connection.execute(
            "SELECT id FROM users ORDER BY last_login_at DESC, id DESC LIMIT 1"
        ).fetchone()
        if row is None:
            return None
        return self.get_user(int(row["id"]))

    @_serialised
    def phone_owner(self) -> User | None:
        """The account whose phone is linked to this machine.

        There is one phone on a machine and it belongs to one account:
        the one that scanned the code.  A phone is somebody's own and
        the messages in it are theirs, so the account is recorded with
        the link, and the record is what says whose messages these are.
        """

        row = self._connection.execute(
            "SELECT user_id FROM connectors WHERE name = ?"
            " ORDER BY connected_at DESC LIMIT 1",
            (self.PHONE_CONNECTOR,),
        ).fetchone()
        if row is None:
            return None
        return self.get_user(int(row["user_id"]))

    # -- sessions --------------------------------------------------------

    @_serialised
    def start_session(self, user: User) -> str:
        token = secrets.token_urlsafe(32)
        expires = _now() + timedelta(days=SESSION_DAYS)
        self._connection.execute(
            "INSERT INTO sessions (token_hash, user_id, created_at, expires_at)"
            " VALUES (?, ?, ?, ?)",
            (self._hash_token(token), user.id, _iso(_now()), _iso(expires)),
        )
        self._connection.commit()
        return token

    @_serialised
    def user_for_token(self, token: str) -> User | None:
        if not token:
            return None
        row = self._connection.execute(
            "SELECT user_id, expires_at FROM sessions WHERE token_hash = ?",
            (self._hash_token(token),),
        ).fetchone()
        if row is None:
            return None
        if row["expires_at"] < _iso(_now()):
            self._connection.execute(
                "DELETE FROM sessions WHERE token_hash = ?", (self._hash_token(token),)
            )
            self._connection.commit()
            return None
        return self.get_user(int(row["user_id"]))

    @_serialised
    def end_session(self, token: str) -> None:
        self._connection.execute(
            "DELETE FROM sessions WHERE token_hash = ?", (self._hash_token(token),)
        )
        self._connection.commit()

    @_serialised
    def prune_sessions(self) -> int:
        cursor = self._connection.execute(
            "DELETE FROM sessions WHERE expires_at < ?", (_iso(_now()),)
        )
        self._connection.commit()
        return cursor.rowcount

    @staticmethod
    def _hash_token(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    # -- conversations ----------------------------------------------------
    #
    # A signed-in student's chats belong to their account, not to the
    # browser that happened to ask.  They are kept in the account
    # database rather than in the service's memory so that they survive a
    # restart of the service: a chat the student can see in the sidebar
    # but cannot reopen after the server was stopped is a broken chat,
    # not a forgotten one.
    #
    # The scoping rule holds here too.  Every read and write takes the
    # signed-in user, so one student can never reach another's thread
    # whatever they name it.

    @_serialised
    def save_conversation(
        self,
        user: User,
        session_id: str,
        *,
        title: str = "",
        turns: list[dict[str, Any]] | None = None,
    ) -> None:
        """Store a conversation of this user's, replacing any earlier one."""

        import json

        sid = (session_id or "").strip() or "default"
        now = _iso(_now())
        self._connection.execute(
            "INSERT INTO conversations (user_id, session_id, title, payload,"
            " created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(user_id, session_id) DO UPDATE SET"
            " title = excluded.title, payload = excluded.payload,"
            " updated_at = excluded.updated_at",
            (
                user.id,
                sid,
                title or "",
                json.dumps(turns or [], ensure_ascii=False),
                now,
                now,
            ),
        )
        self._connection.commit()

    @_serialised
    def list_conversations(self, user: User) -> list[dict[str, Any]]:
        """This user's conversations, newest first.

        The list carries a title, when there is one, and the number of
        turns, so the sidebar can show the student what is there without
        loading every conversation in full.
        """

        import json

        rows = self._connection.execute(
            "SELECT session_id, title, payload, created_at, updated_at"
            " FROM conversations WHERE user_id = ?"
            " ORDER BY updated_at DESC",
            (user.id,),
        ).fetchall()
        listing: list[dict[str, Any]] = []
        for row in rows:
            try:
                turns = json.loads(row["payload"])
            except ValueError:
                turns = []
            listing.append(
                {
                    "id": row["session_id"],
                    "title": row["title"] or "",
                    "at": row["updated_at"],
                    "turns": len(turns) if isinstance(turns, list) else 0,
                }
            )
        return listing

    @_serialised
    def get_conversation(self, user: User, session_id: str) -> dict[str, Any] | None:
        """One conversation of this user's turns, or nothing."""

        import json

        sid = (session_id or "").strip() or "default"
        row = self._connection.execute(
            "SELECT title, payload, created_at, updated_at FROM conversations"
            " WHERE user_id = ? AND session_id = ?",
            (user.id, sid),
        ).fetchone()
        if row is None:
            return None
        try:
            turns = json.loads(row["payload"])
        except ValueError:
            turns = []
        return {
            "id": sid,
            "title": row["title"] or "",
            "at": row["updated_at"],
            "created_at": row["created_at"],
            "turns": turns if isinstance(turns, list) else [],
        }

    @_serialised
    def delete_conversation(self, user: User, session_id: str) -> bool:
        """Forget one conversation.  True when there was one to forget."""

        sid = (session_id or "").strip() or "default"
        cursor = self._connection.execute(
            "DELETE FROM conversations WHERE user_id = ? AND session_id = ?",
            (user.id, sid),
        )
        self._connection.commit()
        return cursor.rowcount > 0

    @_serialised
    def delete_conversations(self, user: User) -> int:
        """Forget every conversation of this user.  How many there were."""

        cursor = self._connection.execute(
            "DELETE FROM conversations WHERE user_id = ?", (user.id,)
        )
        self._connection.commit()
        return int(cursor.rowcount or 0)

    # -- personal records ------------------------------------------------

    @_serialised
    def set_record(self, user: User, key: str, payload: dict[str, Any]) -> None:
        """Store a record fetched from a connector for this user."""

        import json

        self._connection.execute(
            "INSERT INTO records (user_id, key, payload, fetched_at) VALUES (?, ?, ?, ?)"
            " ON CONFLICT(user_id, key) DO UPDATE SET"
            " payload = excluded.payload, fetched_at = excluded.fetched_at",
            (user.id, key, json.dumps(payload), _iso(_now())),
        )
        self._connection.commit()

    @_serialised
    def get_record(self, user: User, key: str) -> dict[str, Any] | None:
        row = self._connection.execute(
            "SELECT payload FROM records WHERE user_id = ? AND key = ?", (user.id, key)
        ).fetchone()
        if row is None:
            return None
        import json

        try:
            return json.loads(row["payload"])
        except ValueError:
            return None

    @_serialised
    def list_records(self, user: User) -> list[dict[str, Any]]:
        """Every cached record of this user, with the time it was read.

        This is the inventory the student is shown when they ask what is
        stored on the machine.  It is read from the same table the
        cached data itself lives in, so what is listed is what is really
        there -- and the key it is listed under is the key the delete
        takes, so the student can remove exactly what they can see.
        """

        rows = self._connection.execute(
            "SELECT key, payload, fetched_at FROM records WHERE user_id = ?"
            " ORDER BY key",
            (user.id,),
        ).fetchall()
        import json

        records: list[dict[str, Any]] = []
        for row in rows:
            try:
                payload = json.loads(row["payload"])
            except ValueError:
                payload = {}
            records.append(
                {
                    "key": row["key"],
                    "payload": payload if isinstance(payload, dict) else {},
                    "fetched_at": row["fetched_at"],
                }
            )
        return records

    @_serialised
    def delete_record(self, user: User, key: str) -> bool:
        """Throw one cached record away.  True when there was one.

        Only the copy goes.  The connection that filled it is a separate
        thing, and a student may want the copy gone without giving the
        account up.
        """

        cursor = self._connection.execute(
            "DELETE FROM records WHERE user_id = ? AND key = ?", (user.id, key)
        )
        self._connection.commit()
        return cursor.rowcount > 0


def session_cookie(token: str, *, secure: bool = False) -> str:
    """The Set-Cookie value for a session."""

    parts = [
        f"{SESSION_COOKIE}={token}",
        "Path=/",
        "HttpOnly",
        "SameSite=Lax",
        f"Max-Age={SESSION_DAYS * 24 * 3600}",
    ]
    if secure:
        parts.append("Secure")
    return "; ".join(parts)


def clear_session_cookie() -> str:
    return f"{SESSION_COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"


def read_session_cookie(cookies: Iterable[tuple[str, str]] | str | None) -> str:
    """Pull the session token out of a Cookie header or a cookie list."""

    if not cookies:
        return ""
    if isinstance(cookies, str):
        for piece in cookies.split(";"):
            name, _, value = piece.strip().partition("=")
            if name == SESSION_COOKIE:
                return value
        return ""
    for name, value in cookies:
        if name == SESSION_COOKIE:
            return value
    return ""
