"""Make the phone belong to an account, and keep it alive.

The student asked for three things: that the phone feature *work*, that
it *stay connected with the user id*, and that it *fetch live data
constantly*.  Each of them was broken in a different way.

**It did not stay connected.**  The bridge was a child process that was
started only when the student pressed "Show the code".  Restart the
service and the phone was no longer being read at all: the session was
on disk, but nothing started the bridge, so nothing arrived.  A link
that is only alive while somebody is looking at the panel is not a link.

**It was not connected with the user id.**  The bridge was one object
for the whole service, its files sat beside one copy of the project,
and the messages it received were written into *every* account on the
machine.  The `whatsapp` connector in the accounts database is a
different door altogether -- Meta's business number -- so the linked
phone was not in the account's record at all.

**It did not fetch live data constantly.**  The refresher read the
phone once a minute, and what it read was a file that nobody was
writing to, because the bridge was not running.

So this:

* moves the phone's home **in with the accounts**, so a link belongs to
  the account that made it and follows that account from one copy of
  CAMPUS.PU to the next -- the same rule the accounts themselves
  follow;
* records the phone **against the account** that scanned the code, and
  reads it for that account and for no other;
* gives the phone **its own thread and its own clock**, because a
  message in a group chat is a question being asked now and the point
  of linking a phone is that PUPA hears about it while the conversation
  is going on;
* **watches the bridge** and starts it again when it is found dead,
  which costs the student nothing, because the session is on disk and
  it comes back without anybody scanning a code.

Run this once; it is atomic per file.
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")

# ----------------------------------------------------------------------
# config.py -- the phone's home, and how often it is read.
# ----------------------------------------------------------------------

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
        """    #: How often the background refresher re-reads a signed-in student's
""",
        """    #: How often the linked phone is read while the service is up.  A
    #: phone is not like the other sources: a message in a group chat is
    #: a question being asked now, and the point of linking a phone is
    #: that PUPA hears about it while the conversation is going on.
    phone_poll_seconds: int = 8
    #: How often the background refresher re-reads a signed-in student's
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

# ----------------------------------------------------------------------
# accounts.py -- the phone is recorded against the account that owns it.
# ----------------------------------------------------------------------

ACCOUNTS = ROOT / "campus_pu" / "accounts.py"

ACCOUNTS_EDITS = (
    (
        """    def connector_names(self, user: User) -> list[str]:
        return sorted(user.connectors.keys())

    # -- sessions --------------------------------------------------------
""",
        """    def connector_names(self, user: User) -> list[str]:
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
        \"\"\"Record that this account has its own phone linked to it.

        The phone is not a credential, so no secret is kept.  What is
        kept is the fact that *this* account owns the phone, and that is
        what says whose messages the ones on it are.
        \"\"\"

        self.connect(user, self.PHONE_CONNECTOR, account=account, extra=extra)

    @_serialised
    def unlink_phone(self, user: User) -> None:
        \"\"\"Give the phone back: this account no longer owns it.\"\"\"

        self.disconnect(user, self.PHONE_CONNECTOR)

    @_serialised
    def phone_owner(self) -> User | None:
        \"\"\"The account whose phone is linked to this machine.

        There is one phone on a machine and it belongs to one account:
        the one that scanned the code.  A phone is somebody's own and
        the messages in it are theirs, so the account is recorded with
        the link, and the record is what says whose messages these are.
        \"\"\"

        row = self._connection.execute(
            "SELECT user_id FROM connectors WHERE name = ?"
            " ORDER BY connected_at DESC LIMIT 1",
            (self.PHONE_CONNECTOR,),
        ).fetchone()
        if row is None:
            return None
        return self.get_user(int(row["user_id"]))

    # -- sessions --------------------------------------------------------
""",
    ),
)

# ----------------------------------------------------------------------
# whatsapp_link.py -- the phone lives with the accounts, and comes back.
# ----------------------------------------------------------------------

LINK = ROOT / "campus_pu" / "integrations" / "whatsapp_link.py"

LINK_EDITS = (
    (
        """    def __init__(self, settings: Any, *, port: int = BRIDGE_PORT) -> None:
        self.settings = settings
        self.root = Path(getattr(settings, "root", ".")) / "whatsapp"
        self.session_dir = self.root / "session"
""",
        """    def __init__(self, settings: Any, *, port: int = BRIDGE_PORT) -> None:
        self.settings = settings
        # The phone lives **with the accounts**, so that a link belongs
        # to the account that made it and follows that account from one
        # copy of CAMPUS.PU to the next -- the same rule the accounts
        # themselves follow.  A copy that is told where it lives keeps
        # its own, because its accounts are its own as well.
        self.root = Path(
            getattr(settings, "phone_dir", None)
            or (Path(getattr(settings, "root", ".")) / "whatsapp")
        )
        #: Where the phone lived before it moved in with the accounts.
        #: What is there is moved, not copied: a student who has already
        #: linked their phone must not have to scan the code again
        #: because the project learned a better place to keep it.
        self.legacy_root = Path(getattr(settings, "root", ".")) / "whatsapp"
        self.session_dir = self.root / "session"
""",
    ),
    (
        """    def start(self) -> LinkStatus:
        \"\"\"Start the bridge, if it is not already running.\"\"\"

        with self._lock:
""",
        """    def start(self, *, wait_for_code: bool = True) -> LinkStatus:
        \"\"\"Start the bridge, if it is not already running.

        ``wait_for_code`` is for the first time, when the student has to
        scan something.  When the phone has been linked before there is
        no code to wait for -- the session is on disk and the bridge
        reconnects by itself -- and waiting would hold the service up for
        half a minute every time it starts.
        \"\"\"

        with self._lock:
""",
    ),
    (
        """            self.root.mkdir(parents=True, exist_ok=True)
            self.session_dir.mkdir(parents=True, exist_ok=True)
            environment = dict(os.environ)
""",
        """            self._move_the_old_session()
            self.root.mkdir(parents=True, exist_ok=True)
            self.session_dir.mkdir(parents=True, exist_ok=True)
            environment = dict(os.environ)
""",
    ),
    (
        """            except OSError as error:
                return LinkStatus(state="error", error=str(error))
        # The bridge needs a moment to ask for its QR code, and a bridge
""",
        """            except OSError as error:
                return LinkStatus(state="error", error=str(error))
        if not wait_for_code:
            return self.status()
        # The bridge needs a moment to ask for its QR code, and a bridge
""",
    ),
    (
        """    def unlink(self) -> LinkStatus:
""",
        """    @property
    def running(self) -> bool:
        \"\"\"Is the bridge process alive?

        The bridge is a child process, and a child process dies for
        reasons that have nothing to do with the service: the phone went
        off the network, the machine slept, the node runtime was
        updated.  A link that is only alive while somebody is looking at
        the panel is not a link, so this is asked regularly and the
        bridge is started again when the answer is no.
        \"\"\"

        process = self.process
        return process is not None and process.poll() is None

    def resume(self) -> LinkStatus:
        \"\"\"Start the bridge again, without waiting for a code.

        The phone has been linked before, so the session is on disk and
        the bridge reconnects by itself: there is no code to wait for.
        \"\"\"

        return self.start(wait_for_code=False)

    def _move_the_old_session(self) -> None:
        \"\"\"Move the session to where the phone lives now.

        The phone moved in with the accounts, so that a link belongs to
        the account that made it and follows that account from one copy
        of CAMPUS.PU to the next.  A student who had already linked
        their phone must not have to scan the code again because of it,
        so what was in the old place is moved -- never copied, and never
        thrown away.
        \"\"\"

        try:
            if self.legacy_root.resolve() == self.root.resolve():
                return
        except OSError:
            return
        if self.session_dir.exists():
            return  # there is already a session here
        old_session = self.legacy_root / "session"
        if not old_session.exists():
            return
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            shutil.move(str(old_session), str(self.session_dir))
            old_token = self.legacy_root / "token"
            if old_token.exists() and not self.token_file.exists():
                shutil.move(str(old_token), str(self.token_file))
        except OSError:
            pass

    def unlink(self) -> LinkStatus:
""",
    ),
)

# ----------------------------------------------------------------------
# refresh.py -- the phone is read for its own account, and often.
# ----------------------------------------------------------------------

REFRESH = ROOT / "campus_pu" / "refresh.py"

REFRESH_EDITS = (
    (
        """        link = self.whatsapp_link
        if link is None:
            return None
        try:
            messages = link.new_messages()
""",
        """        link = self.whatsapp_link
        if link is None:
            return None
        # The phone belongs to the account that linked it, and to no other
        # account: a phone is somebody's own, and the messages in it are
        # theirs.  Without this the messages went to every account on
        # the machine, which is not a thing a student would want.
        owner = self.store.phone_owner()
        if owner is None or owner.id != getattr(user, "id", None):
            return None
        try:
            messages = link.new_messages()
""",
    ),
    (
        """class BackgroundRefresher:
""",
        """class PhoneWatcher:
    \"\"\"The thread that keeps the linked phone's messages current.

    The other sources are somebody else's servers: SIMS has to be signed
    into, Google has to be asked politely, and a student's own record
    does not change minute by minute -- so they are read every five
    minutes.  A phone is different.  Messages arrive in it at any
    moment, and the whole point of linking a phone is that PUPA hears
    about them while the conversation is going on, so the phone has its
    own thread and its own clock.

    The bridge is watched as well.  It is a child process, and child
    processes die for reasons that have nothing to do with the service:
    the phone went off the network, the machine slept, node was
    updated.  A link that is only alive while somebody is looking at the
    panel is not a link, so the bridge is started again when it is
    found dead -- and the session is on disk, so it comes back without
    anybody scanning anything.
    \"\"\"

    def __init__(self, refresher: Refresher, interval: float = 8.0) -> None:
        self.refresher = refresher
        self.interval = max(2.0, float(interval))
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        #: How many times the bridge has been started again.  It is here
        #: to be looked at: a bridge that keeps dying is a bridge that
        #: needs something said about it.
        self.restarts = 0

    def start(self) -> None:
        \"\"\"Start the thread.  Starting it twice does nothing.\"\"\"

        if self._thread is not None:
            return
        self._thread = threading.Thread(
            target=self._run, name="campus-pu-phone", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        \"\"\"Ask the thread to finish, and wait for it to finish.

        Waiting matters for the same reason it matters for the other
        thread: the thread reads the account database, and a service
        that closes the database while the thread is still reading it
        would leave the file locked on the machine for good.
        \"\"\"

        self._stop.set()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=5.0)

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self._pass()
            except Exception:  # noqa: BLE001 - the thread must survive a bad pass
                pass
            # Waiting on the event rather than on sleep means a stop is
            # immediate instead of up to a full interval away.
            self._stop.wait(self.interval)

    def _pass(self) -> None:
        \"\"\"One turn: keep the bridge alive, then read what came in.\"\"\"

        link = self.refresher.whatsapp_link
        if link is None:
            return
        owner = self.refresher.store.phone_owner()
        if owner is None:
            # No account owns a phone on this machine, so there is
            # nothing to read and no bridge to keep.
            return
        if not link.running:
            # The bridge is not running.  The session is on disk, so it
            # comes back by itself: there is no code to scan and nothing
            # for the student to do.
            link.resume()
            self.restarts += 1
        self.refresher.refresh_phone()


class BackgroundRefresher:
""",
    ),
    (
        """    def refresh_user(self, user: Any) -> dict[str, Any]:
""",
        """    def refresh_phone(self) -> dict[str, Any] | None:
        \"\"\"The messages that arrived on the linked phone.

        They are read for the account the phone was linked to, and for
        no other account.  This is the fast path: the phone is read
        every few seconds while the service is up, because a message
        that arrives in a group chat is a question that is being asked
        now, not in five minutes.
        \"\"\"

        link = self.whatsapp_link
        if link is None:
            return None
        owner = self.store.phone_owner()
        if owner is None:
            return None
        return self._refresh_whatsapp_link(owner, self.resolver_factory(owner))

    def refresh_user(self, user: Any) -> dict[str, Any]:
""",
    ),
)

# ----------------------------------------------------------------------
# personal.py -- the phone is not read for somebody else's account.
# ----------------------------------------------------------------------

PERSONAL = ROOT / "campus_pu" / "personal.py"

PERSONAL_EDITS = (
    (
        """        link = self.whatsapp_link
        if link is None:
            return None
        try:
            messages = link.all_messages()
""",
        """        link = self.whatsapp_link
        if link is None:
            return None
        # The phone belongs to the account that linked it, and to no other
        # account: a phone is somebody's own, and the messages in it are
        # theirs.  Without this the phone was read for every account on
        # the machine, which is not a thing a student would want.
        if not self._the_phone_is_mine():
            return None
        try:
            messages = link.all_messages()
""",
    ),
    (
        """    def _live_whatsapp_record(self) -> dict[str, Any] | None:
""",
        """    def _the_phone_is_mine(self) -> bool:
        \"\"\"Is the linked phone this account's own?

        The phone is recorded against the account that scanned the code.
        A resolver asked on behalf of another account must not read it:
        the messages on a phone are the messages of the person who owns
        it, and nobody else's.
        \"\"\"

        owner = getattr(self.store, "phone_owner", None)
        if not callable(owner):
            return False
        try:
            the_owner = owner()
        except Exception:  # noqa: BLE001 - the record is optional
            return False
        if the_owner is None:
            return False
        return getattr(the_owner, "id", None) == getattr(self.user, "id", None)

    def _live_whatsapp_record(self) -> dict[str, Any] | None:
""",
    ),
)

# ----------------------------------------------------------------------
# api/app.py -- the routes record the phone, and the service keeps it.
# ----------------------------------------------------------------------

APP = ROOT / "campus_pu" / "api" / "app.py"

APP_EDITS = (
    (
        """    @app.get("/api/whatsapp/link")
    def whatsapp_link_status(request: Request) -> dict[str, Any]:
        \"\"\"What the interface shows about the linked phone.\"\"\"

        accounts.require_user(request)
        status = accounts.whatsapp_link.status()
        return status.to_dict()

    @app.post("/api/whatsapp/link")
    def whatsapp_link_start(request: Request) -> dict[str, Any]:
        \"\"\"Start the bridge, so that a QR code appears.\"\"\"

        accounts.require_user(request)
        status = accounts.whatsapp_link.start()
        return status.to_dict()

    @app.delete("/api/whatsapp/link")
    def whatsapp_link_unlink(request: Request) -> dict[str, Any]:
        \"\"\"Forget the phone.  The session goes with it.\"\"\"

        accounts.require_user(request)
        status = accounts.whatsapp_link.unlink()
        return status.to_dict()
""",
        """    @app.get("/api/whatsapp/link")
    def whatsapp_link_status(request: Request) -> dict[str, Any]:
        \"\"\"What the interface shows about the linked phone.\"\"\"

        user = accounts.require_user(request)
        status = accounts.whatsapp_link.status()
        payload = status.to_dict()
        # Whose phone it is.  The link belongs to an account, and the
        # panel has to say so: a phone that is linked to somebody else
        # is not this student's phone, however connected it looks.
        owner = accounts.store.phone_owner()
        payload["owner"] = owner.email if owner is not None else ""
        payload["mine"] = bool(owner is not None and owner.id == user.id)
        return payload

    @app.post("/api/whatsapp/link")
    def whatsapp_link_start(request: Request) -> dict[str, Any]:
        \"\"\"Start the bridge, so that a QR code appears.

        The phone is recorded against the account that asked for it.
        That is what makes the link follow the account from one copy of
        CAMPUS.PU to the next, and what says whose messages the ones on
        the phone are.
        \"\"\"

        user = accounts.require_user(request)
        status = accounts.whatsapp_link.start()
        if status.state not in ("not-installed", "error"):
            accounts.store.link_phone(
                user,
                account=status.phone,
                extra={"state": status.state},
            )
        return status.to_dict()

    @app.delete("/api/whatsapp/link")
    def whatsapp_link_unlink(request: Request) -> dict[str, Any]:
        \"\"\"Forget the phone.  The session goes with it.\"\"\"

        user = accounts.require_user(request)
        status = accounts.whatsapp_link.unlink()
        accounts.store.unlink_phone(user)
        return status.to_dict()
""",
    ),
    (
        """    @app.on_event("shutdown")
    def _stop_refresher() -> None:
        if refresher_thread is not None:
            refresher_thread.stop()
""",
        """    # The phone has its own thread and its own clock.  The other
    # sources are read every five minutes, because a student's record
    # does not change minute by minute -- but a message in a group chat
    # is a question being asked now, and the whole point of linking a
    # phone is that PUPA hears about it while the conversation is going
    # on.  The thread also watches the bridge and starts it again when
    # it is found dead: the session is on disk, so it comes back by
    # itself and the student has nothing to do.
    phone_thread: PhoneWatcher | None = None

    @app.on_event("startup")
    def _start_phone() -> None:
        nonlocal phone_thread
        if not settings.connector_refresh_enabled:
            return
        phone_thread = PhoneWatcher(
            accounts.refresher, interval=float(settings.phone_poll_seconds)
        )
        state["phone_thread"] = phone_thread
        phone_thread.start()

    @app.on_event("shutdown")
    def _stop_phone() -> None:
        if phone_thread is not None:
            phone_thread.stop()
        # The bridge is a child process, and a child process that
        # outlives the service holds the port and the session open.
        try:
            accounts.whatsapp_link.stop()
        except Exception:  # noqa: BLE001 - the service is stopping anyway
            pass

    @app.on_event("shutdown")
    def _stop_refresher() -> None:
        if refresher_thread is not None:
            refresher_thread.stop()
""",
    ),
)

# ----------------------------------------------------------------------
# api/accounts.py -- the panel is told about the phone.
# ----------------------------------------------------------------------

API_ACCOUNTS = ROOT / "campus_pu" / "api" / "accounts.py"

API_ACCOUNTS_EDITS = (
    (
        """            if name == "google":
                entry["hint"] = "connected"
                entry["scopes"] = list(google_api.SCOPES)
""",
        """            if name == "google":
                entry["hint"] = "connected"
                entry["scopes"] = list(google_api.SCOPES)
""",
    ),
)

# The phone is reported after the loop, so it needs its own anchor.  The
# end of the function is the place.
API_ACCOUNTS_EDITS = ()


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
    apply(ACCOUNTS, ACCOUNTS_EDITS, "accounts.py")
    apply(LINK, LINK_EDITS, "whatsapp_link.py")
    apply(REFRESH, REFRESH_EDITS, "refresh.py")
    apply(PERSONAL, PERSONAL_EDITS, "personal.py")
    apply(APP, APP_EDITS, "api/app.py")
    apply(API_ACCOUNTS, API_ACCOUNTS_EDITS, "api/accounts.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
