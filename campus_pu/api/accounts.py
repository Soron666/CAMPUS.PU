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
  Zoom, WhatsApp.  A connector that is not configured reports "not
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
    read_session_cookie,
)
from ..config import Settings
from ..integrations import google as google_api
from ..integrations import sims as sims_api
from ..integrations import whatsapp as whatsapp_api
from ..integrations import zoom as zoom_api
from ..personal import PersonalResolver, share_to_whatsapp

#: The connectors a student can authorise.
CONNECTORS = ("sims", "google", "zoom", "whatsapp")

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

    # -- the store -----------------------------------------------------

    @property
    def store(self) -> AccountStore:
        if self._store is None:
            self._store = AccountStore(
                Path(self.settings.accounts_db),
                master_key=Path(self.settings.accounts_key),
            )
        return self._store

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

        return PersonalResolver(
            account_store=self.store, user=user, settings=self.settings
        )

    def conversation_key(self, user: User | None, session_id: str) -> str:
        """Which conversation a request belongs to.

        A signed-in student's conversation is keyed by their account, not
        by whatever the browser sent.  That is the scoping rule in one
        line: two students cannot reach each other's thread, however
        they name it.
        """

        if user is not None:
            return f"user-{user.id}"
        return (session_id or "").strip() or "default"


def build_router(settings: Settings, app_state: dict[str, Any]) -> APIRouter:
    """Build the account router for one application."""

    router = APIRouter()
    accounts = Accounts(settings, app_state)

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
            raise HTTPException(status_code=400, detail=str(error)) from error

        notes: list[str] = []
        if payload.sims_username.strip() and payload.sims_password:
            check = _check_sims(payload.sims_username.strip(), payload.sims_password)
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

    def _connector_status(user: User) -> dict[str, Any]:
        """What is connected, and what it is called.  No secrets."""

        status: dict[str, Any] = {}
        store = _store()
        for name in CONNECTORS:
            data = store.connector_for(user, name)
            if not data:
                status[name] = {"connected": False}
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
            if name == "zoom":
                entry["hint"] = "token saved" if data.get("secret") else "app credentials"
            if name == "whatsapp":
                entry["hint"] = "connected"
                entry["groups"] = extra.get("groups", [])
            if name == "google":
                entry["hint"] = "connected"
                entry["scopes"] = list(google_api.SCOPES)
            status[name] = entry
        return status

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
                check = _check_sims(account.strip(), secret)
                if check["checked"] and not check["ok"]:
                    raise HTTPException(
                        status_code=400,
                        detail="SIMS did not accept that username and password.",
                    )
            store.connect(user, "sims", secret=secret, account=account.strip())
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
            if not extra.get("client_id") or not extra.get("client_secret"):
                raise HTTPException(
                    status_code=400,
                    detail="The client id and client secret of your own Google "
                    "Cloud project are needed.",
                )
            store.connect(user, "google", secret="", account=account, extra=extra)

        return {"connected": True, "connector": name, "connectors": _connector_status(user)}

    @router.delete("/me/connectors/{name}")
    def disconnect(name: str, request: Request) -> dict[str, Any]:
        """Remove a connection, and the records that came from it."""

        if name not in CONNECTORS:
            raise HTTPException(status_code=404, detail="There is no such connector.")
        user = _require_user(request)
        store = _store()
        store.disconnect(user, name)
        store.set_record(user, name, {})
        return {"connected": False, "connector": name, "connectors": _connector_status(user)}

    # -- Google OAuth ---------------------------------------------------

    @router.get("/me/google/authorise")
    def google_authorise(request: Request) -> dict[str, Any]:
        """The Google consent URL for this student.

        The student opens it, signs in with their own Google account, and
        Google sends the code back to ``/oauth/google/callback``.
        """

        user = _require_user(request)
        data = _store().connector_for(user, "google") or {}
        extra = data.get("extra") or {}
        client_id = extra.get("client_id", "")
        if not client_id:
            raise HTTPException(
                status_code=400,
                detail="Add your Google Cloud client id and secret first.",
            )
        state = _new_state(user)
        redirect = str(request.base_url).rstrip("/") + "/oauth/google/callback"
        return {
            "url": google_api.authorisation_url(
                client_id=client_id,
                redirect_uri=redirect,
                state=state,
            ),
            "scopes": list(google_api.SCOPES),
        }

    def _new_state(user: User) -> str:
        import secrets as _secrets

        token = _secrets.token_urlsafe(24)
        states = app_state.setdefault("oauth_states", {})
        states[token] = {"user_id": user.id, "at": time.time()}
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
        data = store.connector_for(user, "google") or {}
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
            "google",
            secret="",
            account=data.get("account", "") or user.email,
            extra={**extra, "tokens": tokens.to_dict()},
        )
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

        token = resolver._google_access_token()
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
                        for work in google_api.coursework(token, course["id"]):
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
                summary["notes"].append(f"Google Classroom could not be read: {error}")

            try:
                summary["calendar"] = google_api.upcoming_events(token)
            except google_api.GoogleError as error:
                summary["notes"].append(f"Google Calendar could not be read: {error}")

        zoom_credentials = resolver._zoom_credentials()
        if zoom_credentials.configured():
            try:
                summary["zoom"] = zoom_api.list_meetings(zoom_credentials)
            except zoom_api.ZoomError as error:
                summary["notes"].append(f"Zoom could not be read: {error}")

        return summary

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
        messages = whatsapp_api.CloudApi.parse_incoming(payload)
        app_state.setdefault("whatsapp_messages", []).extend(messages)
        return {"received": len(messages)}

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


def _check_sims(username: str, password: str) -> dict[str, Any]:
    """Check a SIMS sign-in.

    ``checked`` says whether SIMS actually answered.  A network failure
    is reported as ``checked: False`` so the caller can decide to keep
    the credentials anyway rather than throwing them away over a
    dropped connection.
    """

    session = sims_api.SimsSession(username=username)
    try:
        session.login(password)
    except sims_api.SimsAuthError:
        return {"ok": False, "checked": True, "detail": "SIMS did not accept those credentials."}
    except sims_api.SimsError as error:
        return {"ok": False, "checked": False, "detail": str(error)}
    return {"ok": True, "checked": True, "detail": "signed in"}
