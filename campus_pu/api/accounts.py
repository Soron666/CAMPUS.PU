"""The account surface: sign up, sign in, and the connectors behind it.

CAMPUS.PU started as a single-user tool.  A personal assistant cannot
be one: the whole point of it is that it knows *who* is asking, and the
answer it gives has to belong to that person and to nobody else.

So this module holds the HTTP side of that promise:

* ``/signup`` creates an account and, if the student gave them, connects
  their SIMS credentials in the same step -- the credentials are
  encrypted before they touch the disk (:mod:`campus_pu.secrets`).
* ``/login`` and ``/logout`` manage the session cookie.  The token in
  the cookie is opaque and stored as a hash, so a copy of the database is
  not a copy of the sessions.
* ``/me/connectors/{name}`` manages the connections: SIMS, Google,
  Zoom, WhatsApp, and the two collectors -- the university's website and
  its Facebook page.  A connector that is not configured reports "not
  connected" -- it never pretends.
* ``/personal/summary`` and the ``/personal/*`` action endpoints give
  the student their own record, their coursework, their calendar, and
  the meeting links.

Two rules are enforced here rather than left to the callers:

1. **Every read of a personal record goes through the signed-in
   user.**  There is no endpoint anywhere in this project that takes a
   student id and returns that student's records.  A request that is not
   signed in gets a 401, not somebody else's data.
2. **A secret is never echoed.**  Credentials go in; a masked hint comes
   out.  The interface can say "signed in as soron@b" and that is all it
   ever learns about the password.
"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from ..accounts import (
    SESSION_COOKIE,
    AccountStore,
    User,
    clear_session_cookie,
    migrate_accounts,
    read_session_cookie,
)
from ..config import Settings
from ..integrations import facebook as facebook_api
from ..integrations import google as google_api
from ..integrations import google_session as google_session_api
from ..integrations import sims as sims_api
from ..integrations import web as web_api
from ..integrations import whatsapp as whatsapp_api
from ..integrations import zoom as zoom_api
from ..personal import PersonalResolver, share_to_whatsapp
from ..refresh import Refresher, parse_webhook_messages

#: The connectors a student can authorise.
#:
#: The first four are the student's own services.  The last two are the
#: university's public material, collected the way the capstone paper
#: collects it (arXiv:2511.04172, section III-A): the pages of the
#: website and the posts of the Facebook page.  They are kept with the
#: rest of the student's profile -- the hashes, the timestamps and the
#: earlier versions -- while the documents themselves go into the
#: corpus, where they can be cited.
CONNECTORS = ("sims", "google", "zoom", "whatsapp", "website", "facebook")

#: How long an OAuth state token is good for.
OAUTH_STATE_TTL = 900


# ----------------------------------------------------------------------
# request bodies
# ----------------------------------------------------------------------


class SignupRequest(BaseModel):
    """A new account."""

    name: str = Field(..., min_length=1, description="The student's name.")
    email: str = Field(..., min_length=3, description="The student's email address.")
    password: str = Field(..., min_length=8, description="A password of their own choosing.")
    #: Optional at sign-up, required before a personal question can be
    #: answered.  A student may well not know their SIMS username yet.
    sims_username: str = Field(default="", description="Their SIMS username.")
    sims_password: str = Field(default="", description="Their SIMS password.")


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)


class ConnectorRequest(BaseModel):
    """The credentials for one connector."""

    account: str = Field(default="", description="The username or id the service knows them by.")
    secret: str = Field(default="", description="The password or token. Never returned.")
    extra: dict[str, Any] = Field(default_factory=dict, description="Service-specific settings.")
    verify: bool = Field(default=True, description="Check the credentials before saving them.")


class ShareRequest(BaseModel):
    text: str = Field(..., min_length=1, description="The message to share.")
    phone: str = Field(default="", description="A phone number; blank opens WhatsApp to choose.")


class MeetRequest(BaseModel):
    title: str = Field(..., min_length=1)
    start: str = Field(..., min_length=1, description="ISO 8601, e.g. 2026-03-09T10:00:00+06:00.")
    duration_minutes: int = Field(default=60, ge=15, le=480)
    attendees: list[str] = Field(default_factory=list)
    description: str = Field(default="")


class ZoomRequest(BaseModel):
    topic: str = Field(..., min_length=1)
    start_time: str = Field(default="")
    duration_minutes: int = Field(default=60, ge=15, le=480)
    agenda: str = Field(default="")


class _AccountPersonalResolver(PersonalResolver):
    """Keep command status tied to the signed-in user's Google slots."""

    def command_records(self) -> Any:
        # The base command collector only has an empty/not-empty view of
        # Classroom.  Keep the same user's old courses before it attempts
        # a live read, then restore them explicitly as stale if that read
        # returns no usable courses.
        kept = self._cached_record("classroom", max_age=None) or {}
        kept_courses = list(kept.get("courses") or [])
        note_start = len(self._notes)
        records = super().command_records()
        if "Google Classroom" not in records.unread_sources:
            records.classroom_status = "available"
            return records

        state = self._google_state()
        classroom_notes = [
            str(note)
            for note in self._notes[note_start:]
            if "classroom" in str(note).lower() or "coursework" in str(note).lower()
        ]
        records.classroom_reason = " ".join(classroom_notes)

        if state == "none":
            records.classroom_status = "not_connected"
        elif kept_courses:
            records.courses = kept_courses
            records.unread_sources.remove("Google Classroom")
            records.classroom_status = "stale"
            if state == "linked":
                cause = "the saved Google session needs to be signed in again"
            elif classroom_notes:
                cause = "the latest read failed: " + " ".join(classroom_notes)
            else:
                cause = "the latest read returned no course data"
            records.classroom_notice = (
                "Google Classroom is connected, but "
                + cause
                + "; this answer uses an older saved reading."
            )
        elif state == "linked":
            records.classroom_status = "needs_sign_in"
        elif classroom_notes:
            records.classroom_status = "read_failed"
        else:
            records.classroom_status = "empty"
        return records


# ----------------------------------------------------------------------
# the router
# ----------------------------------------------------------------------


class Accounts:
    """The account service: who is signed in, and what they have connected.

    Both the HTTP router and the chat endpoint go through this one
    object, so there is exactly one way to find out who is asking.
    """

    def __init__(self, settings: Settings, app_state: dict[str, Any]) -> None:
        self.settings = settings
        self.app_state = app_state
        self._store: AccountStore | None = None
        self._refresher: Refresher | None = None
        #: The link to the student's own phone, by QR code.  It is made
        #: when it is first asked for, so a service that never needs it
        #: never touches Node.
        self._whatsapp_link: Any = None
        #: Guards the opening of the store, so that a request and the
        #: background refresher cannot open it twice between them.
        self._store_lock = threading.Lock()
        #: Set when the service has been closed.  A closed service does
        #: not open the database again: a background thread that reached
        #: the store after the shutdown would otherwise leave the file
        #: open on the machine for good.
        self._closed = False

    # -- the store -----------------------------------------------------

    @property
    def store(self) -> AccountStore:
        # The lock matters.  The store is opened the first time an
        # account is touched, and the background refresher can reach it
        # at the same moment as a request does.  Without the lock, both
        # of them see an empty slot and both open the database, and the
        # second connection is never closed -- which on Windows leaves
        # the file locked for good.
        with self._store_lock:
            if self._closed:
                raise RuntimeError(
                    "the account service has been closed; it cannot be reopened"
                )
            if self._store is None:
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
            return self._store

    @property
    def refresher(self) -> Refresher:
        """The thing that keeps this student's own record current.

        It is one object for the whole service, so the background thread
        and a request that asks for a refresh are looking at the same
        record and cannot disagree about what it says.
        """

        if self._refresher is None:
            self._refresher = Refresher(
                store_factory=lambda: self.store,
                resolver_factory=self.resolver,
                settings=self.settings,
                whatsapp_link=self.whatsapp_link,
            )
        return self._refresher

    @property
    def whatsapp_link(self) -> Any:
        """The link to the student's own phone, by QR code.

        It is one object for the whole service, so the bridge is
        started once and the messages it receives are read once.  It is
        created on first use, and it is optional: a service with no
        bridge installed still works, and the interface says so.
        """

        if self._whatsapp_link is None:
            from ..integrations import whatsapp_link as link_api

            self._whatsapp_link = link_api.WhatsAppLink(self.settings)
        return self._whatsapp_link

    # -- the linked phone -------------------------------------------------

    def adopt_the_phone(self) -> None:
        """Give the phone on this machine to the account that owns it.

        The phone is recorded against the account that linked it.  A
        phone that was linked before that record existed -- or by a copy
        of CAMPUS.PU that has since been replaced -- has no owner, and an
        unowned phone is a phone that nobody reads: the messages on it go
        nowhere and the bridge is not even started.

        So the account that signed in last takes it.  One machine, one
        phone, one account, and the student who linked their phone does
        not have to link it again because the project learned to keep a
        record of it.
        """

        link = self.whatsapp_link
        # The phone moves first.  A phone that was linked before the
        # project kept a record of it is still in the place it was
        # linked in, and the service will not start the bridge for a
        # phone nobody owns -- so the phone is moved before anybody is
        # asked to own it.
        link.move_the_phone()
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

    def current_user(self, request: Request) -> User | None:
        """The signed-in user, or nobody."""

        token = read_session_cookie(request.headers.get("cookie"))
        if not token:
            return None
        return self.store.user_for_token(token)

    def require_user(self, request: Request) -> User:
        user = self.current_user(request)
        if user is None:
            raise HTTPException(status_code=401, detail="You have to sign in first.")
        return user

    def resolver(self, user: User) -> PersonalResolver:
        """The personal-context resolver for one student."""

        return _AccountPersonalResolver(
            account_store=self.store,
            user=user,
            settings=self.settings,
            # The link to the student's own phone, so that the messages
            # can be read live and not only when the refresher collects
            # them.  It is the one object for the whole service, so the
            # bridge is not started twice.
            whatsapp_link=self.whatsapp_link,
        )

    def close(self) -> None:
        """Close the account database, if it was ever opened.

        The database is opened the first time an account is touched, and
        on Windows an open SQLite file cannot be copied or deleted.  A
        service that has stopped should leave nothing behind it, so the
        database is closed with the service.
        """

        store = self._store
        if store is None:
            return
        self._closed = True
        self._store = None
        try:
            store.close()
        except Exception:  # noqa: BLE001 - a database that is already closed is not a failure
            pass

    def conversation_key(self, user: User | None, session_id: str) -> str:
        """Which conversation a request belongs to.

        A signed-in student's conversation is keyed by their account, not
        by whatever the browser sent.  That is the scoping rule in one
        line: two students cannot reach each other's thread, however
        they name it.
        """

        # The account is in the key, so two students still cannot reach
        # each other's thread -- but each *chat* of one student is its own
        # conversation.  (It used to be the account alone, which made
        # every chat in the sidebar open the same thread, and made
        # "delete this chat" impossible to mean anything.)
        sid = (session_id or "").strip() or "default"
        if user is not None:
            return f"user-{user.id}:{sid}"
        return sid


def build_router(
    settings: Settings, app_state: dict[str, Any], accounts: Accounts
) -> APIRouter:
    """Build the account router for one application.

    The account service is *given* rather than built here, so that the
    router and the chat endpoint share one object -- and one open
    connection to the account database.  Two services would mean two
    connections, and the database file would be held open twice over
    for no reason at all.
    """

    router = APIRouter()

    # -- the store -----------------------------------------------------

    def _store() -> AccountStore:
        return accounts.store

    def _current_user(request: Request) -> User | None:
        return accounts.current_user(request)

    def _require_user(request: Request) -> User:
        return accounts.require_user(request)

    def _set_session(response: Response, user: User) -> None:
        token = _store().start_session(user)
        response.set_cookie(
            SESSION_COOKIE,
            token,
            httponly=True,
            samesite="lax",
            max_age=30 * 24 * 3600,
            path="/",
        )

    # -- sign up, sign in, sign out -------------------------------------

    @router.post("/signup")
    def signup(payload: SignupRequest, response: Response) -> dict[str, Any]:
        """Create an account, and connect SIMS if the student gave it.

        The SIMS password is encrypted before it is written, and it is
        never sent back.  When it is given, it is checked against SIMS
        first -- but a network failure does not block the sign-up, and
        the student is told which of the two happened.
        """

        store = _store()
        try:
            user = store.create_user(
                name=payload.name,
                email=payload.email,
                password=payload.password,
            )
        except ValueError as error:
            # The address is already here.  That is the one case where
            # the copy matters: the account exists, so the student is
            # on the right copy and only the password was wrong.
            raise HTTPException(
                status_code=400,
                detail=(
                    str(error)
                    + " This copy of CAMPUS.PU is: "
                    + str(settings.root)
                ),
            ) from error

        notes: list[str] = []
        if payload.sims_username.strip() and payload.sims_password:
            check = _check_sims(
                payload.sims_username.strip(),
                payload.sims_password,
                settings.sims_base_url,
            )
            if check["ok"]:
                store.connect(
                    user,
                    "sims",
                    secret=payload.sims_password,
                    account=payload.sims_username.strip(),
                )
                notes.append("Your SIMS account is connected.")
            elif check["checked"]:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        "The account was created, but SIMS did not accept that "
                        "username and password, so it was not saved."
                    ),
                )
            else:
                # SIMS could not be reached.  The credentials are saved
                # anyway and checked the first time a question needs
                # them; refusing the sign-up over a network problem would
                # be worse than the problem.
                store.connect(
                    user,
                    "sims",
                    secret=payload.sims_password,
                    account=payload.sims_username.strip(),
                )
                notes.append(
                    "SIMS could not be reached just now, so your credentials "
                    "were saved and will be checked when they are first used."
                )

        _set_session(response, user)
        return {"user": user.public(), "notes": notes}

    @router.post("/login")
    def login(payload: LoginRequest, response: Response) -> dict[str, Any]:
        """Sign in."""

        try:
            user = _store().authenticate(payload.email, payload.password)
        except ValueError as error:
            # The address may be known to **another copy** of the
            # assistant and not to this one.  Each copy keeps its own
            # accounts, so a student with two copies signs in to the
            # wrong one and is told the password is wrong -- for an
            # address that is right on the copy where the account lives.
            #
            # So this copy says which one it is.
            if _store().get_user_by_email(payload.email) is None:
                raise HTTPException(
                    status_code=401,
                    detail=(
                        "There is no account for that address on this copy of "
                        "CAMPUS.PU. Each copy keeps its own accounts, so you are "
                        "either on a different copy than the one you signed up "
                        "on, or the account has to be created here. This copy "
                        "is: " + str(settings.root)
                    ),
                ) from error
            raise HTTPException(status_code=401, detail=str(error)) from error
        _set_session(response, user)
        return {"user": user.public()}

    @router.post("/logout")
    def logout(request: Request, response: Response) -> dict[str, Any]:
        """Sign out and forget the session."""

        token = read_session_cookie(request.headers.get("cookie"))
        if token:
            _store().end_session(token)
        response.delete_cookie(SESSION_COOKIE, path="/")
        response.headers["Set-Cookie"] = clear_session_cookie()
        return {"signed_out": True}

    # -- the students on this machine --------------------------------------
    #
    # **There is one student on this machine.**  There used to be a
    # panel that kept a list of the students on the machine and a form
    # to add another one, and the machine kept a SIMS record, a Google
    # account and a phone for each of them.  That is gone.
    #
    # A laptop belongs to one student, and what a student has more than
    # one of is not their own account -- it is their **Google account**.
    # The course Gmail of their own and the Gmail of a group they sit
    # in are both classrooms worth answering from, and those are kept
    # side by side under "Your connections", each with its own session
    # and its own encrypted password.  So the list that is gone is the
    # list of students, and the list that is here is the list of Google
    # accounts, and the record of each is read and the courses are put
    # together afterwards.

    @router.get("/me")
    def me(request: Request) -> dict[str, Any]:
        """Who am I, and what have I connected?

        Signed out, this still answers -- with ``signed_in: false`` --
        because the interface has to know whether to show the account
        panel at all.
        """

        user = _current_user(request)
        if user is None:
            return {"signed_in": False, "user": None, "connectors": {}}
        return {
            "signed_in": True,
            "user": user.public(),
            "connectors": _connector_status(user),
        }

    # -- connectors ----------------------------------------------------

    def _whatsapp_status() -> dict[str, Any]:
        """What the student needs to point Meta at this service.

        It is here before WhatsApp is connected as well as after: the
        webhook address is what Meta has to be given, and the student
        needs it *before* they can connect anything.
        """

        base = str(app_state.get("base_url", "")).rstrip("/")
        return {
            "webhook_url": (base + "/whatsapp/webhook") if base else "",
            "webhook_ready": bool(
                str(app_state.get("whatsapp_verify_token", "")).strip()
            ),
        }

    def _google_signin_status(user: User, slot: str = "google") -> dict[str, Any]:
        """What the browser sign-in is doing, or what it said.

        It is read the same way whether Google is connected or not,
        because the sign-in that is *about to happen* is the one the
        student is watching for: a record that is only attached to a
        connected connector is a record the panel never shows.

        A student can have more than one Google account, and each of
        them is signed in on its own, so each of them has its own
        record of how its sign-in went.
        """

        signin = _store().get_record(user, _the_signin_record(slot)) or {}
        return {
            "status": str(signin.get("status", "") or ""),
            "step": str(signin.get("step", "") or ""),
            "detail": str(signin.get("detail", "") or ""),
            "reason": str(signin.get("reason", "") or ""),
        }

    def _google_accounts(user: User) -> list[dict[str, Any]]:
        """Every Google account this student has connected.

        A student can have more than one: the course account of their
        own and the account of a group they sit in.  The panel shows
        one row for each of them, and the answer is read from all of
        them.
        """

        store = _store()
        accounts: list[dict[str, Any]] = []
        for slot in store.connector_slots(user, "google"):
            data = store.connector_for(user, slot) or {}
            if not data:
                continue
            extra = data.get("extra") or {}
            state = _google_state(data)
            accounts.append(
                {
                    "slot": slot,
                    "account": data.get("account", "") or extra.get("email", ""),
                    "connected_at": data.get("connected_at", ""),
                    "state": state,
                    "signed_in": state in ("oauth", "session"),
                    "method": "oauth"
                    if state == "oauth"
                    else ("password" if data.get("secret") else ""),
                    "password_kept": bool(_google_password_of(data)),
                    "signin": _google_signin_status(user, slot),
                }
            )
        return accounts

    def _connector_status(user: User) -> dict[str, Any]:
        """What is connected, and what it is called.  No secrets."""

        status: dict[str, Any] = {}
        store = _store()
        for name in CONNECTORS:
            data = store.connector_for(user, name)
            if not data:
                status[name] = {"connected": False}
                if name == "whatsapp":
                    status[name].update(_whatsapp_status())
                if name == "google":
                    # A sign-in that is going on, or that failed, has to
                    # be visible **while the connector is not
                    # connected** -- that is exactly when the student
                    # needs to be told what the window is doing.  It
                    # was not: the record was only attached to a
                    # connected connector, so the panel showed nothing
                    # at the one moment it had something to say.
                    status[name]["signin"] = _google_signin_status(user)
                continue
            extra = data.get("extra") or {}
            entry: dict[str, Any] = {
                "connected": True,
                "account": data.get("account", ""),
                "connected_at": data.get("connected_at", ""),
            }
            if name == "sims":
                # The account is the username, which is safe to show.
                # The password is *not* shown, not even partly: four
                # characters of somebody's SIMS password is four
                # characters of their password.
                entry["hint"] = "password saved"
                # What was read, and when.  The badge says the
                # credentials are saved; this says whether the record
                # can be read, which is the thing the student actually
                # wants to know.
                entry.update(_sims_state(extra))
            if name == "zoom":
                entry["hint"] = "token saved" if data.get("secret") else "app credentials"
            if name == "whatsapp":
                entry["hint"] = "connected"
                entry["groups"] = extra.get("groups", [])
                entry.update(_whatsapp_status())
            if name == "google":
                entry["hint"] = "connected"
                entry["scopes"] = list(google_api.SCOPES)
                # Whether the Cloud credentials are already in place, so
                # that the panel can ask for the student's Google
                # address alone and not for the client id again.  They
                # are optional: the panel connects with an address and
                # a password, and the client id is only for the OAuth
                # route.
                entry["has_client"] = bool(
                    extra.get("client_id") and extra.get("client_secret")
                )
                # A session is a signed-in Google account that needs no
                # client id, no secret and no token.  A token is the
                # other way in, and a student may have used either.
                # Which of Google's four states this connection is in.
                # The panel asks the same question the answer asks, and
                # gives the same answer: a panel that says "connected"
                # while the answer says "not connected" leaves the
                # student with two truths and no way of telling which
                # one is real.
                state = _google_state(data)
                entry["state"] = state
                entry["signed_in"] = state in ("oauth", "session")
                entry["method"] = "oauth" if state == "oauth" else (
                    "password" if data.get("secret") else ""
                )
                entry["email"] = data.get("account", "") or extra.get("email", "")
                entry["account"] = entry["email"]
                # Whether the Google password is kept beside the session.
                # When it is, the assistant can sign in again by itself
                # the next time Google asks, and the panel says so.
                entry["password_kept"] = bool(_google_password_of(data))
                # A sign-in that is going on in a browser window.  The
                # panel shows it, because a student who has been told
                # "a window has opened" needs to be able to see what
                # that window is doing.
                entry["signin"] = _google_signin_status(user)
                # Every Google account this student has connected.  A
                # student can have more than one -- their own course
                # account and the account of a group they sit in -- and
                # the panel shows one row for each of them.
                entry["accounts"] = _google_accounts(user)
            if name == "website":
                urls = list(extra.get("urls") or [])
                entry["hint"] = f"{len(urls)} page{'s' if len(urls) != 1 else ''} watched"
                entry["urls"] = urls
            if name == "facebook":
                entry["hint"] = extra.get("page") or data.get("account") or "connected"
                entry["page"] = extra.get("page") or data.get("account", "")
            status[name] = entry
        # The linked phone is a connection too, and the panel has to say
        # so: "your phone is not connected" while the phone is sitting
        # there linked is a lie.  It is reported after the doors above,
        # because it is not one of them -- it is the phone the student
        # already has, and it belongs to one account.
        phone = store.connector_for(user, "phone")
        if phone:
            # Two facts, and they are not the same fact:
            #
            #   * the **record** -- this account owns a phone on this
            #     machine, and the number is the one it was linked with;
            #   * the **live link** -- whether the bridge is talking to
            #     WhatsApp right now, so that the messages are read.
            #
            # This said "your phone is linked" from the record alone,
            # while the card beside it said "not linked" from the live
            # link: two truths about one thing, and no way for the
            # student to tell which was real.
            #
            # So "connected" is the live truth -- it is the same word
            # every other connector uses -- and the record is reported
            # beside it, so that the fact that this phone belongs to
            # this account is not lost.
            live = accounts.whatsapp_link.status()
            linked = bool(live.linked)
            status["phone"] = {
                "connected": linked,
                "recorded": True,
                "account": phone.get("account", ""),
                "connected_at": phone.get("connected_at", ""),
                "state": live.state,
                "hint": (
                    "your phone is linked"
                    if linked
                    else "your phone is linked to this account, but it is not "
                    "connected right now"
                ),
            }
        return status

    @router.post("/me/connectors/{name}/test")
    def test_connector(name: str, request: Request) -> dict[str, Any]:
        """Read the connector's record now, and say what came back.

        The student presses one button and sees whether the record can
        be read -- without having to ask a question about it and wait
        for an answer that may not come.
        """

        if name != "sims":
            raise HTTPException(
                status_code=404, detail="Only the SIMS record can be tested."
            )
        user = _require_user(request)
        store = _store()
        credentials = store.connector_for(user, "sims")
        if not credentials or not credentials.get("secret"):
            raise HTTPException(status_code=400, detail="SIMS is not connected.")
        state = _read_sims(
            credentials.get("account", ""), credentials.get("secret", "")
        )
        store.set_connector_extra(user, "sims", _the_state_of_a_read(state))
        kept = store.connector_for(user, "sims") or {}
        state = _sims_state(kept.get("extra") or {})
        # The account goes with it: the card says whose record this is
        # beside everything else it says, and a test that took the
        # account away left the card saying less than it did before.
        state["account"] = kept.get("account", "")
        return {"sims": state}

    @router.get("/me/connectors")
    def connectors(request: Request) -> dict[str, Any]:
        """The state of every connector for the signed-in student."""

        user = _require_user(request)
        return {"connectors": _connector_status(user)}

    @router.put("/me/connectors/{name}")
    def connect(name: str, payload: ConnectorRequest, request: Request) -> dict[str, Any]:
        """Authorise one connector.

        The secret is encrypted before it is stored, and the response
        contains a mask of it rather than the secret itself.
        """

        if name not in CONNECTORS:
            raise HTTPException(status_code=404, detail="There is no such connector.")
        user = _require_user(request)
        store = _store()

        secret = payload.secret or ""
        extra = dict(payload.extra or {})
        account = payload.account or ""

        if name == "sims":
            if not account.strip() or not secret:
                raise HTTPException(
                    status_code=400,
                    detail="A SIMS username and password are both needed.",
                )
            if payload.verify:
                check = _check_sims(account.strip(), secret, settings.sims_base_url)
                if check["checked"] and not check["ok"]:
                    raise HTTPException(
                        status_code=400,
                        detail="SIMS did not accept that username and password.",
                    )
            store.connect(user, "sims", secret=secret, account=account.strip())
            # **The connection is not the record.**  The record is read
            # now, and what came back is kept beside the connection, so
            # the card can say "42 records, last read at 21:14" instead
            # of a green badge and nothing else.  A sign-in that works
            # and a record that cannot be read are two different
            # things, and the student has to be able to tell them apart.
            state = _read_sims(account.strip(), secret, settings.sims_base_url)
            store.set_connector_extra(user, "sims", _the_state_of_a_read(state))
        elif name == "zoom":
            if not secret and not (
                extra.get("account_id") and extra.get("client_id") and extra.get("client_secret")
            ):
                raise HTTPException(
                    status_code=400,
                    detail="A Zoom personal access token, or an account id with a "
                    "client id and secret, is needed.",
                )
            store.connect(user, "zoom", secret=secret, account=account, extra=extra)
        elif name == "whatsapp":
            if not extra.get("phone_number_id") or not extra.get("access_token"):
                raise HTTPException(
                    status_code=400,
                    detail="A WhatsApp phone number id and a permanent access token "
                    "are needed to post into a group.",
                )
            store.connect(user, "whatsapp", secret="", account=account, extra=extra)
        elif name == "google":
            # Two ways in, and the first one needs nothing the student
            # does not already have.
            #
            # A Google address and a password: the session that comes
            # back is kept, and so is the password, encrypted, beside
            # it.  The password is kept because Google asks for it
            # again -- the session it hands out is a session, and Google
            # checks it -- and a student who has to type it again every
            # few weeks has not really connected anything.  No client
            # id, no client secret, no OAuth token, no Google Cloud
            # project.
            #
            # A client id and a secret: the OAuth route, for anyone who
            # has already made a Google Cloud project.  It still works,
            # and it is still optional.
            #
            # **A student can have more than one Google account.**  The
            # course account of their own and the account of a group
            # they sit in are both classrooms worth answering from, and
            # each one is kept beside the others: the first keeps the
            # plain name and the rest are numbered, so the connection
            # that was there first is not moved.
            address = (account or "").strip()
            slot = _the_google_slot(store, user, address)
            stored = store.connector_for(user, slot) or {}
            previous = stored.get("extra") or {}
            merged = dict(previous)
            for key, value in (extra or {}).items():
                if value:
                    merged[key] = value
            address = address or stored.get("account", "")
            if secret:
                if not address:
                    raise HTTPException(
                        status_code=400,
                        detail="A Google address and a password are both needed.",
                    )
                # The browser comes first, and the reason is a measured
                # one: asked as a script, Google's sign-in answers with a
                # captcha, and a captcha cannot be solved by a program.
                # The direct route is kept for the machine that has no
                # browser at all, and it is not the road taken first.
                #
                # The window is the student's own Chrome, started here
                # and attached to, so that Google is not answering a
                # browser that says it is automated.
                if _browser_sign_in_ready() and _start_browser_sign_in(
                    user, address, secret, store, slot
                ):
                    return {
                        "connected": False,
                        "browser": True,
                        "detail": (
                            "A browser window has opened on your screen and "
                            "Google's own sign-in form is in it. The sign-in "
                            "is typed for you -- answer Google yourself if it "
                            "asks for a captcha or a verification code. This "
                            "panel will say when it is done."
                        ),
                    }
                try:
                    session = google_session_api.sign_in(address, secret)
                except google_session_api.GoogleAuthError as error:
                    # Google's own reason, in its own words.  A captcha
                    # is not a wrong password and must not be reported as
                    # one, because the student would go and change a
                    # password that was fine.
                    raise HTTPException(status_code=400, detail=str(error)) from error
                store.connect(
                    user,
                    slot,
                    secret=_google_secret(session, secret),
                    account=address,
                    extra={**merged, "email": address, "method": "password"},
                )
            elif merged.get("client_id") and merged.get("client_secret"):
                store.connect(
                    user,
                    slot,
                    secret="",
                    account=address,
                    extra={**merged, "method": "oauth"},
                )
            else:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        "Google Classroom connects with your Google address "
                        "and your Google password. Nothing else is needed."
                    ),
                )
        elif name == "website":
            # The pages to watch.  There is no secret here: the website
            # is public, and what is kept is the list of pages, not a
            # password.
            urls = [url.strip() for url in (extra.get("urls") or []) if url.strip()]
            if not urls:
                urls = list(web_api.DEFAULT_URLS)
            extra = dict(extra)
            extra["urls"] = urls
            store.connect(user, "website", secret="", account=account, extra=extra)
        elif name == "facebook":
            page = (extra.get("page") or account or "").strip()
            token = (extra.get("access_token") or secret or "").strip()
            if not page:
                raise HTTPException(
                    status_code=400,
                    detail="The Facebook page to collect is needed -- its name or its id.",
                )
            if not token:
                raise HTTPException(
                    status_code=400,
                    detail="A Facebook page access token is needed to read a page's "
                    "posts. Take one from the Meta developer console with the "
                    "pages_read_engagement permission.",
                )
            extra = dict(extra)
            extra["page"] = facebook_api.page_reference(page)
            extra["access_token"] = token
            store.connect(user, "facebook", secret=token, account=extra["page"], extra=extra)
            if payload.verify:
                try:
                    facebook_api.fetch_posts(extra["page"], token, limit=1)
                except facebook_api.FacebookError as error:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Facebook did not accept that page and token: {error}",
                    ) from error

        if name == "google":
            # A changed Google account set makes the joined Classroom
            # record stale until all connected accounts are read again.
            store.set_record(user, "classroom", {})
        return {"connected": True, "connector": name, "connectors": _connector_status(user)}

    @router.delete("/me/connectors/{name}")
    def disconnect(
        name: str, request: Request, account: str = ""
    ) -> dict[str, Any]:
        """Remove a connection, and the records that came from it.

        A Google account is one of several, so the address says which
        one is to be removed.  Without an address the whole connector
        goes, which is what the other connectors do.
        """

        if name not in CONNECTORS:
            raise HTTPException(status_code=404, detail="There is no such connector.")
        user = _require_user(request)
        store = _store()

        if name == "google" and account.strip():
            wanted = account.strip().lower()
            removed = False
            for slot in store.connector_slots(user, "google"):
                data = store.connector_for(user, slot) or {}
                if str(data.get("account", "") or "").strip().lower() != wanted:
                    continue
                store.disconnect(user, slot)
                removed = True
            if not removed:
                raise HTTPException(
                    status_code=404, detail="That Google account is not connected."
                )
            # The classroom that was read is thrown away: it holds the
            # courses of the account that was just removed, and those
            # are not to be answered from.  The other accounts are read
            # again within the minute.
            store.set_record(user, "classroom", {})
            return {
                "connected": False,
                "connector": name,
                "connectors": _connector_status(user),
            }

        store.disconnect(user, name)
        store.set_record(user, name, {})
        return {"connected": False, "connector": name, "connectors": _connector_status(user)}

    @router.post("/me/connectors/google/reconnect")
    def reconnect_google(request: Request, account: str = "") -> dict[str, Any]:
        """Sign in to Google again, in a browser, with the password kept.

        Google asks for the password again every so often -- the
        session it hands out is a session, and Google checks it -- and
        a student who has to type the password into the panel every few
        weeks has not really connected anything.

        So the password is kept encrypted beside the session, and the
        sign-in is done by the machine: a window opens on the student's
        own screen, Google's form is filled in, and the student only
        has to answer Google itself if it asks for a captcha.
        """

        from ..integrations import google_browser as google_browser_api

        user = _require_user(request)
        store = _store()
        # **Which** Google account is to be signed in again.  A student
        # can have several of them, and the address says which one;
        # without an address it is the first one -- the account that was
        # connected first.
        slot = _the_google_slot_of(store, user, account)
        credentials = store.connector_for(user, slot) or {}
        password = _google_password_of(credentials)
        address = str(credentials.get("account", "") or "")
        if not address:
            address = str((credentials.get("extra") or {}).get("email") or "")
        if not address:
            raise HTTPException(
                status_code=400,
                detail="Google is not connected for this account.",
            )
        if not password:
            raise HTTPException(
                status_code=400,
                detail=(
                    "This connection was made before the Google password was "
                    "kept, so the sign-in cannot be done for you. Disconnect "
                    "Google and connect it again, and the password will be "
                    "kept encrypted from then on."
                ),
            )
        if not _browser_sign_in_ready():
            raise HTTPException(status_code=400, detail=google_browser_api.missing_reason())
        _start_browser_sign_in(user, address, password, store, slot)
        return {
            "connected": False,
            "browser": True,
            "detail": (
                "A browser window has opened on your screen and Google's own "
                "sign-in form is in it. The sign-in is typed for you -- answer "
                "Google yourself if it asks for a captcha or a verification "
                "code. This panel will say when it is done."
            ),
        }

    # -- Google OAuth ---------------------------------------------------

    @router.get("/me/google/authorise")
    def google_authorise(request: Request, account: str = "") -> dict[str, Any]:
        """The Google consent URL for this student.

        The student opens it, signs in with their own Google account, and
        Google sends the code back to ``/oauth/google/callback``.

        The address the student gave when they connected the connector
        goes into Google's sign-in box as ``login_hint``, so the only
        thing they have to type on Google's page is their password.  A
        password typed on Google's own page never reaches this machine.
        """

        user = _require_user(request)
        store = _store()
        slot = _the_google_slot_of(store, user, account)
        data = store.connector_for(user, slot) or {}
        extra = data.get("extra") or {}
        client_id = extra.get("client_id", "")
        if not client_id:
            raise HTTPException(
                status_code=400,
                detail="Add your Google Cloud client id and secret first.",
            )
        state = _new_state(user, slot)
        redirect = str(request.base_url).rstrip("/") + "/oauth/google/callback"
        login_hint = account.strip() or data.get("account", "") or ""
        return {
            "url": google_api.authorisation_url(
                client_id=client_id,
                redirect_uri=redirect,
                state=state,
                # The student's own Google address goes into Google's
                # sign-in box, so all they have to type there is their
                # password -- on Google's page, not on this one.
                login_hint=login_hint,
            ),
            "scopes": list(google_api.SCOPES),
            "login_hint": login_hint,
        }

    def _new_state(user: User, slot: str = "google") -> str:
        import secrets as _secrets

        token = _secrets.token_urlsafe(24)
        states = app_state.setdefault("oauth_states", {})
        states[token] = {"user_id": user.id, "slot": slot, "at": time.time()}
        # Drop the states that are too old to be useful.
        for key, value in list(states.items()):
            if time.time() - value.get("at", 0) > OAUTH_STATE_TTL:
                states.pop(key, None)
        return token

    @router.get("/oauth/google/callback")
    def google_callback(code: str = "", state: str = "") -> dict[str, Any]:
        """Where Google sends the student back to."""

        states = app_state.get("oauth_states", {})
        record = states.pop(state, None)
        if not record:
            raise HTTPException(status_code=400, detail="That authorisation link has expired.")
        if time.time() - record.get("at", 0) > OAUTH_STATE_TTL:
            raise HTTPException(status_code=400, detail="That authorisation link has expired.")
        if not code:
            raise HTTPException(status_code=400, detail="Google did not send an authorisation code.")

        store = _store()
        user = store.get_user(int(record["user_id"]))
        if user is None:
            raise HTTPException(status_code=400, detail="That account no longer exists.")
        slot = str(record.get("slot") or "google")
        data = store.connector_for(user, slot) or {}
        extra = data.get("extra") or {}
        redirect = _redirect_uri(extra)
        try:
            tokens = google_api.exchange_code(
                code=code,
                client_id=extra.get("client_id", ""),
                client_secret=extra.get("client_secret", ""),
                redirect_uri=redirect,
            )
        except google_api.GoogleError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        store.connect(
            user,
            slot,
            secret="",
            account=data.get("account", "") or user.email,
            extra={**extra, "tokens": tokens.to_dict()},
        )
        store.set_record(user, "classroom", {})
        return {"connected": True, "connector": "google", "connectors": _connector_status(user)}

    def _redirect_uri(extra: dict[str, Any]) -> str:
        override = extra.get("redirect_uri", "")
        if override:
            return str(override)
        base = app_state.get("base_url", "")
        if base:
            return str(base).rstrip("/") + "/oauth/google/callback"
        return "http://127.0.0.1:8077/oauth/google/callback"

    # -- the student's own record ---------------------------------------

    def _resolver(user: User) -> PersonalResolver:
        return accounts.resolver(user)

    @router.get("/personal/summary")
    def personal_summary(request: Request) -> dict[str, Any]:
        """Everything the assistant can see of this student's own record."""

        user = _require_user(request)
        resolver = _resolver(user)
        summary: dict[str, Any] = {
            "connectors": _connector_status(user),
            "sims": {},
            "classroom": [],
            "calendar": [],
            "zoom": [],
            "notes": [],
        }

        sims_data = _store().get_record(user, "sims") or {}
        facts = sims_data.get("facts") or []
        if facts:
            grouped = sims_api.group_facts([sims_api.Fact(**item) for item in facts])
            summary["sims"] = {
                section: [fact.as_text() for fact in items]
                for section, items in grouped.items()
            }
            summary["sims_fetched_at"] = sims_data.get("_fetched_at", "")
        elif _store().connector_for(user, "sims"):
            summary["notes"].append(
                "SIMS is connected but has not been read yet. Ask a question "
                "about your own record and it will be."
            )

        # Google: by the OAuth token if there is one, and by the
        # password session if there is not.  The student may have
        # connected either way, and the panel shows the same thing
        # whichever way it was done.
        #
        # **A password session is shown as the answering path read it.**
        # The panel used to make a reading of its own, over plain HTTP,
        # and a plain HTTP reading cannot renew a session that has gone
        # old -- it has no way to answer Google's password prompt.  So
        # the panel said "the session may have ended -- sign in again"
        # while the answer, read a moment later in a browser, worked
        # and had renewed the session by itself.  The panel shows the
        # record that path keeps, so the two cannot disagree.
        token = resolver._google_access_token()
        session = None if token else resolver._google_session()
        if token or session:
            if token:
                try:
                    for course in google_api.courses(token):
                        entry = {
                            "name": course["name"],
                            "section": course["section"],
                            "teacher": course["teacher"],
                            "assignments": [],
                        }
                        try:
                            works = google_api.coursework(token, course["id"])
                            for work in works:
                                entry["assignments"].append(
                                    {
                                        "title": work["title"],
                                        "due": work.get("due"),
                                        "state": work.get("state"),
                                        "link": work.get("link", ""),
                                    }
                                )
                        except google_api.GoogleError:
                            pass
                        summary["classroom"].append(entry)
                except google_api.GoogleError as error:
                    summary["notes"].append(
                        f"Google Classroom could not be read: {error}"
                    )
                try:
                    summary["calendar"] = google_api.upcoming_events(token)
                except google_api.GoogleError as error:
                    summary["notes"].append(
                        f"Google Calendar could not be read: {error}"
                    )
            else:
                record = _store().get_record(user, "classroom") or {}
                for course in record.get("courses") or []:
                    summary["classroom"].append(
                        {
                            "name": course.get("name", ""),
                            "section": course.get("section", ""),
                            "teacher": course.get("teacher", ""),
                            "assignments": [
                                {
                                    "title": work.get("title", ""),
                                    "due": work.get("due", ""),
                                    "state": work.get("state", ""),
                                    "link": work.get("link", ""),
                                }
                                for work in (course.get("assignments") or [])
                            ],
                        }
                    )
                events = (_store().get_record(user, "calendar") or {}).get("events")
                if events:
                    summary["calendar"] = events
                if not record.get("courses"):
                    summary["notes"].append(
                        "Google Classroom is connected but has not been read yet. "
                        "Ask a question about your own record and it will be."
                    )

        zoom_credentials = resolver._zoom_credentials()
        if zoom_credentials.configured():
            try:
                summary["zoom"] = zoom_api.list_meetings(zoom_credentials)
            except zoom_api.ZoomError as error:
                summary["notes"].append(f"Zoom could not be read: {error}")

        # The collected pages and posts.  The documents themselves live in
        # the corpus, where they can be cited; what is here is the
        # student's own record of the collection -- what was collected,
        # when, and whether it had changed.
        website = _store().get_record(user, "website") or {}
        if website.get("pages"):
            summary["website"] = [
                {
                    "url": page.get("url", ""),
                    "title": page.get("title", ""),
                    "sha256": page.get("sha256", ""),
                    "fetched_at": page.get("fetched_at", ""),
                    "error": page.get("error", ""),
                }
                for page in website.get("pages", {}).values()
            ]
            summary["website_fetched_at"] = website.get("fetched_at", "")

        facebook = _store().get_record(user, "facebook") or {}
        if facebook.get("posts"):
            summary["facebook"] = [
                {
                    "id": post.get("id", ""),
                    "message": (post.get("message") or "")[:280],
                    "created_time": post.get("created_time", ""),
                    "permalink_url": post.get("permalink_url", ""),
                }
                for post in facebook.get("posts", {}).values()
            ]
            summary["facebook_page"] = facebook.get("page", "")
            summary["facebook_fetched_at"] = facebook.get("fetched_at", "")

        return summary

    @router.post("/personal/refresh")
    def personal_refresh(request: Request) -> dict[str, Any]:
        """Re-read the student's own record now.

        The refresher keeps it current on its own, every few minutes.
        This is the door for the student who does not want to wait: it
        re-reads SIMS, Classroom, Calendar and Zoom for this account
        and reports what came back and what did not.  A source that
        fails is named, rather than being quietly left out.
        """

        user = _require_user(request)
        report = accounts.refresher.refresh_user(user)
        return {
            "refreshed": report.get("refreshed", []),
            "errors": report.get("errors", {}),
            "at": report.get("at", 0.0),
        }

    @router.post("/personal/share")
    def personal_share(payload: ShareRequest, request: Request) -> dict[str, Any]:
        """A link that opens WhatsApp with a message ready to send.

        This door needs no configuration at all, which is why it is the
        one the interface offers first.
        """

        _require_user(request)
        return {"url": share_to_whatsapp(payload.text, phone=payload.phone)}

    @router.get("/personal/links")
    def personal_links(request: Request) -> dict[str, Any]:
        """Where the browser goes to open Meet and Zoom.

        These are public addresses -- nobody's account is behind any of
        them -- so this does not need a signed-in student.  That matters
        for one reason beyond tidiness: the interface asks for them on
        every page load, and a 401 in the console on every signed-out
        page is the sort of thing that teaches people to ignore the
        console.
        """

        return {
            "meet": google_api.open_meet_url(),
            "zoom": zoom_api.open_zoom_url(),
            "classroom": "https://classroom.google.com",
            "sms": "http://sims.presidency.edu.bd",
        }

    @router.post("/personal/meet")
    def personal_meet(payload: MeetRequest, request: Request) -> dict[str, Any]:
        """Put a meeting on the student's calendar and get a Meet link."""

        user = _require_user(request)
        resolver = _resolver(user)
        token = resolver._google_access_token()
        if not token:
            raise HTTPException(
                status_code=400,
                detail="Google Calendar is not connected for this account.",
            )
        try:
            event = google_api.create_meet_event(
                token,
                title=payload.title,
                start=payload.start,
                duration_minutes=payload.duration_minutes,
                attendees=payload.attendees,
                description=payload.description,
            )
        except google_api.GoogleError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        _store().set_record(user, "meet", event)
        return {"event": event, "meet_link": event.get("meet_link", "")}

    @router.post("/personal/zoom")
    def personal_zoom(payload: ZoomRequest, request: Request) -> dict[str, Any]:
        """Create a Zoom meeting with the student's own credentials."""

        user = _require_user(request)
        resolver = _resolver(user)
        credentials = resolver._zoom_credentials()
        if not credentials.configured():
            raise HTTPException(
                status_code=400,
                detail="Zoom is not connected for this account.",
            )
        try:
            meeting = zoom_api.create_meeting(
                credentials,
                topic=payload.topic,
                start_time=payload.start_time,
                duration_minutes=payload.duration_minutes,
                agenda=payload.agenda,
            )
        except zoom_api.ZoomError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        _store().set_record(user, "zoom_meeting", meeting)
        return {"meeting": meeting, "join_url": meeting.get("join_url", "")}

    @router.post("/personal/whatsapp/send")
    def personal_whatsapp_send(payload: ShareRequest, request: Request) -> dict[str, Any]:
        """Post a message into a WhatsApp group, with the Cloud API."""

        user = _require_user(request)
        data = _store().connector_for(user, "whatsapp") or {}
        extra = data.get("extra") or {}
        client = whatsapp_api.CloudApi(
            phone_number_id=extra.get("phone_number_id", ""),
            access_token=extra.get("access_token", ""),
        )
        try:
            result = client.send_text(payload.text, to=payload.phone)
        except whatsapp_api.WhatsAppError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        return {"sent": True, "result": result}

    # -- the WhatsApp webhook -------------------------------------------

    @router.post("/whatsapp/webhook")
    async def whatsapp_webhook(request: Request) -> dict[str, Any]:
        """Meta's webhook: the handshake and the incoming messages.

        The handshake is checked against the verification token the
        student configured, so somebody else cannot point their webhook
        at this service and have it accepted.
        """

        mode = request.query_params.get("hub.mode", "")
        token = request.query_params.get("hub.verify_token", "")
        challenge = request.query_params.get("hub.challenge", "")
        if mode == "subscribe":
            expected = str(app_state.get("whatsapp_verify_token", ""))
            try:
                return {"hub.challenge": whatsapp_api.CloudApi.verify_webhook(
                    mode, token, challenge, expected
                )}
            except whatsapp_api.WhatsAppError as error:
                raise HTTPException(status_code=403, detail=str(error)) from error

        try:
            payload = json.loads(await_body(request))
        except ValueError:
            payload = {}
        # Each delivery says which business number it arrived on, and
        # that number is what the student configured when they connected
        # WhatsApp.  Matching the two is what makes a message personal:
        # a message that could not be matched belongs to nobody, and it
        # is not shown to anybody rather than shown to the wrong person.
        stored = 0
        unmatched = 0
        for number_id, message in parse_webhook_messages(payload):
            owner = accounts.store.user_for_whatsapp_number(number_id)
            if owner is None:
                unmatched += 1
                continue
            if accounts.refresher.store_whatsapp_message(owner, message):
                stored += 1
        return {"received": stored + unmatched, "stored": stored, "unmatched": unmatched}

    return router


async def await_body(request: Request) -> str:
    """The body of a request, as text."""

    return (await request.body()).decode("utf-8", errors="replace")


def _mask(secret: str) -> str:
    """A hint about a secret that is not the secret.

    Four characters of a password is four characters of a password, so
    this is only ever used for an *identifier* -- a username, an account
    number -- and never for a credential.
    """

    if not secret:
        return ""
    if len(secret) <= 4:
        return "*" * len(secret)
    return "*" * (len(secret) - 4) + secret[-4:]


def _read_sims(username: str, password: str, base_url: str = "") -> dict[str, Any]:
    """Read the student's SIMS record and say what came back.

    A sign-in that works is not a record that can be read: SIMS can
    accept the credentials and hold no attendance page at all.  So the
    record is read, and what came back -- how many facts, and which
    pages failed -- is kept beside the connection.  The reason is kept
    too, in the reader's own words, so the panel can say "SIMS login
    failed" or "no attendance page found" instead of a badge.
    """

    session = sims_api.SimsSession(
        username=username, base_url=base_url or sims_api.DEFAULT_BASE_URL
    )
    try:
        session.login(password)
        facts = session.read()
    except sims_api.SimsAuthError as error:
        return {
            "ok": False,
            "error": str(error) or "SIMS did not accept those credentials.",
            "facts": 0,
            "pages": 0,
        }
    except sims_api.SimsError as error:
        return {"ok": False, "error": str(error), "facts": 0, "pages": 0}
    errors = session.page_errors()
    return {
        "ok": bool(facts),
        "error": "; ".join(errors) if errors else "",
        "facts": len(facts),
        "pages": len(session.pages),
    }


def _the_state_of_a_read(state: dict[str, Any]) -> dict[str, Any]:
    """What a read of the record found, in the shape it is kept in."""

    import time

    return {
        "last_fetched_at": time.time(),
        "last_error": str(state.get("error") or ""),
        "facts_read": int(state.get("facts") or 0),
        "pages_read": int(state.get("pages") or 0),
        "read_ok": bool(state.get("ok")),
    }


def _sims_state(extra: dict[str, Any]) -> dict[str, Any]:
    """What is known about the last read of the student's SIMS record."""

    fetched = float(extra.get("last_fetched_at") or 0)
    facts = int(extra.get("facts_read") or 0)
    error = str(extra.get("last_error") or "")
    return {
        "last_fetched_at": fetched,
        "facts_read": facts,
        "last_error": error,
        "read_ok": bool(extra.get("read_ok")),
        # The state is about the **read**: a read that brought back
        # records is not a failed read, even when one page of it failed
        # and the error says which one.  Ninety-three records and one
        # page that timed out is a read with a problem in it, not a
        # failure.
        "state": (
            "not read yet"
            if not fetched
            else ("read, " + str(facts) + " records")
            if facts
            else "the last read failed"
        ),
    }


def _check_sims(username: str, password: str, base_url: str = "") -> dict[str, Any]:
    """Check a SIMS sign-in.

    ``checked`` says whether SIMS actually answered.  A network failure
    is reported as ``checked: False`` so the caller can decide to keep
    the credentials anyway rather than throwing them away over a
    dropped connection.
    """

    session = sims_api.SimsSession(
        username=username, base_url=base_url or sims_api.DEFAULT_BASE_URL
    )
    try:
        session.login(password)
    except sims_api.SimsAuthError:
        return {"ok": False, "checked": True, "detail": "SIMS did not accept those credentials."}
    except sims_api.SimsError as error:
        return {"ok": False, "checked": False, "detail": str(error)}
    return {"ok": True, "checked": True, "detail": "signed in"}


def _google_state(data: dict[str, Any]) -> str:
    """Which of Google's four states this connection is in.

    * ``oauth``   -- there is an access token;
    * ``session`` -- there is a password session with cookies in it;
    * ``linked``  -- the connector is there, but the session it keeps is
      empty, so the session has to be made again;
    * ``none``    -- Google was never connected.

    The panel and the answer both ask this question, and they must give
    the same answer.
    """

    extra = (data or {}).get("extra") or {}
    tokens = extra.get("tokens") or {}
    if tokens.get("access_token"):
        return "oauth"
    if _google_cookies(data):
        return "session"
    if data:
        return "linked"
    return "none"


def _google_cookies(data: dict[str, Any]) -> list[Any]:
    """The cookies in the connector's blob, when it keeps a session."""

    blob = (data or {}).get("secret") or ""
    if not blob:
        return []
    try:
        payload = json.loads(blob)
    except (ValueError, TypeError):
        return []
    if not isinstance(payload, dict):
        return []
    cookies = payload.get("cookies")
    return cookies if isinstance(cookies, list) else []


def _google_password_of(data: dict[str, Any]) -> str:
    """The Google password in the connector's blob, when it keeps one.

    The blob is encrypted by the account store, and the password sits
    in it beside the session: the session Google hands out is a
    session, and Google asks for the password again.  The password is
    never returned to the browser -- only whether there is one.
    """

    blob = (data or {}).get("secret") or ""
    if not blob:
        return ""
    try:
        payload = json.loads(blob)
    except (ValueError, TypeError):
        return ""
    if not isinstance(payload, dict):
        return ""
    return str(payload.get("password") or "")


def _the_signin_record(slot: str = "google") -> str:
    """The name of the record that holds one Google account's sign-in.

    The first Google account keeps the name it has always had and the
    rest are numbered, so the record of the account that was signed in
    first is not moved.
    """

    if slot == "google":
        return "google_signin"
    return "google_signin:" + slot


def _the_google_slot(store: AccountStore, user: User, address: str) -> str:
    """The name a Google connection is to be stored under.

    A student can have more than one Google account.  The first one
    keeps the plain name and the rest are numbered, so the connection
    that was there first is not moved and a new one sits beside it.

    An address that is already connected is that connection, so
    connecting it again is an update of it and not a second copy.  An
    address that is not connected is given a slot of its own -- unless
    no address was given at all, which is a change to the account that
    was there first.
    """

    wanted = (address or "").strip().lower()
    slots = store.connector_slots(user, "google")
    if wanted:
        for slot in slots:
            data = store.connector_for(user, slot) or {}
            if str(data.get("account", "") or "").strip().lower() == wanted:
                return slot
    elif slots:
        return slots[0]
    return store.next_connector_slot(user, "google")


def _the_google_slot_of(
    store: AccountStore, user: User, address: str
) -> str:
    """The name an **existing** Google connection is stored under.

    A student can have more than one Google account, and this says
    which one an instruction is about: the address names it, and
    without an address it is the first one -- the account that was
    connected first.

    An address that is not connected is a refusal and not a new
    connection.  A sign-in that is asked for an account the student does
    not have is a mistake, and the machine must not quietly answer it
    by making one.
    """

    wanted = (address or "").strip().lower()
    slots = store.connector_slots(user, "google")
    if wanted:
        for slot in slots:
            data = store.connector_for(user, slot) or {}
            if str(data.get("account", "") or "").strip().lower() == wanted:
                return slot
        raise HTTPException(
            status_code=404, detail="That Google account is not connected."
        )
    if not slots:
        raise HTTPException(
            status_code=400, detail="Google is not connected for this account."
        )
    return slots[0]


def _google_secret(session: Any, password: str) -> str:
    """The blob that keeps a Google session.

    It holds the cookies Google gave back, and the password beside
    them.  The password is there so that the assistant can repair the
    session itself: Google asks for the password again when the
    session has gone old, and the reading answers that question from
    what the store holds instead of sending the student to the panel.

    The blob is encrypted by the account store -- the same place the
    SIMS password already lives -- and it never leaves this machine.
    """

    data = dict(session.to_dict())
    if password:
        data["password"] = str(password)
    return json.dumps(data)


def _browser_sign_in_ready() -> bool:
    """Can this machine open a real browser to sign in with?

    It is the answer to a captcha: a captcha cannot be solved by a
    program, but it can be solved by a person, and a person needs a
    window to do it in.
    """

    from ..integrations import google_browser as google_browser_api

    try:
        return google_browser_api.available()
    except Exception:  # noqa: BLE001 - no browser is a "no", not a crash
        return False


def _start_browser_sign_in(
    user: User,
    address: str,
    secret: str,
    store: AccountStore,
    slot: str = "google",
) -> bool:
    """Open a browser and sign in there, in the background.

    The sign-in is a **window the student uses**, so it cannot be done
    inside the request: the student has to see the captcha and answer
    it.  So the request answers straight away -- "a window has opened"
    -- and the thread finishes the job and writes the result down for
    the panel to read.

    The password is used once, to type into Google's own form, and it
    is kept encrypted in the account store beside the session, so that
    the assistant can sign in again by itself when Google asks.  What
    is kept is never written in the clear.

    The store is passed in rather than looked up: this helper sits
    outside the router, and the router's own store accessor is inside
    it.  A name that is not in scope is a ``NameError`` at the moment
    the student presses the button, and the whole browser sign-in
    failed with one.
    """

    from ..integrations import google_browser as google_browser_api

    store.set_record(
        user,
        _the_signin_record(slot),
        {"status": "running", "step": "opening a browser", "started_at": time.time()},
    )

    def tell(step: str) -> None:
        """Say what the window is doing, so the panel can show it."""

        try:
            current = store.get_record(user, "google_signin") or {}
            current["step"] = step
            store.set_record(user, "google_signin", current)
        except Exception:  # noqa: BLE001 - the telling is not the point
            pass

    def run() -> None:
        """The sign-in, in a thread, while the student answers Google."""

        try:
            session = google_browser_api.sign_in(address, secret, on_step=tell)
        except google_session_api.GoogleAuthError as error:
            try:
                store.set_record(
                    user,
                    _the_signin_record(slot),
                    {
                        "status": "failed",
                        "reason": error.reason,
                        "detail": str(error),
                        "at": time.time(),
                    },
                )
            except Exception:  # noqa: BLE001
                pass
            return
        except Exception as error:  # noqa: BLE001 - reported, not hidden
            try:
                store.set_record(
                    user,
                    _the_signin_record(slot),
                    {"status": "failed", "detail": str(error), "at": time.time()},
                )
            except Exception:  # noqa: BLE001
                pass
            return
        try:
            store.connect(
                user,
                slot,
                secret=_google_secret(session, secret),
                account=address,
                extra={"email": address, "method": "password"},
            )
            store.set_record(user, "classroom", {})
            store.set_record(
                user,
                _the_signin_record(slot),
                {
                    "status": "signed_in",
                    "step": "signed in",
                    "email": address,
                    "at": time.time(),
                },
            )
        except Exception as error:  # noqa: BLE001 - reported, not hidden
            try:
                store.set_record(
                    user,
                    _the_signin_record(slot),
                    {"status": "failed", "detail": str(error), "at": time.time()},
                )
            except Exception:  # noqa: BLE001
                pass

    thread = threading.Thread(target=run, name="google-browser-signin", daemon=True)
    thread.start()
    return True
