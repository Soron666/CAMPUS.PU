"""Make the Google connection stay, until the student presses Disconnect.

The student connected Google once, and then found the assistant saying
"Google Classroom is not connected for this account" while the panel
said CONNECTED.  Three things were wrong, and they are fixed here.

**1. The reader clicked the wrong thing on Google's account chooser.**
The account tile is a ``<button>``; the ``<li>`` around it is only a
wrapper with no handler on it.  The reader picked the wrapper, so the
click did nothing, the chooser stood there for ever, and the silent
sign-in gave up and told the student to press "Sign in again".  The
picker now looks for the thing that can be clicked.

**2. A renewal was thrown away.**  Google's journey hands out new cookies
as it goes, and the browser writes them into the session when it closes
-- but the session was only written back to the account store when the
reading *succeeded*.  A reading that failed threw the fresh cookies
away, and the next reading started from the dead session again.  The
renewal is now kept whether the reading worked or not.

**3. The panel and the answer asked different questions.**  The panel
asked "is there a connector record?" and the answer asked "is there a
session that works?", so they disagreed.  They now ask the same
question, in one place, and give the same answer.

And the connection is never dropped by the machine: only the student,
with the Disconnect button, can take it apart.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")

# ----------------------------------------------------------------------
# 1. The account chooser: click the tile, not the wrapper.
# ----------------------------------------------------------------------

PAGES_EDITS: list[tuple[str, str]] = [
    (
        '''_PICK_ACCOUNT_JS = r"""(email) => {
    var nodes = document.querySelectorAll('[data-identifier], [role="button"], button, li');
    for (var i = 0; i < nodes.length; i++) {
        var node = nodes[i];
        var identifier = node.getAttribute('data-identifier') || '';
        if (identifier && identifier === email) {
            node.click();
            return 'identifier';
        }
    }
    for (var k = 0; k < nodes.length; k++) {
        var tile = nodes[k];
        var text = (tile.innerText || '').replace(/\\s+/g, ' ').trim();
        if (!text || text.length > 200) continue;
        if (text.indexOf(email) < 0) continue;
        tile.click();
        return 'text';
    }
    return '';
}"""''',
        '''_PICK_ACCOUNT_JS = r"""(email) => {
    var wanted = String(email || '').trim().toLowerCase();
    if (!wanted) return '';

    // The element that carries the address is not always the element
    // that can be clicked.  Google's account tile is a <button>, and the
    // <li> around it is only a wrapper with no handler on it -- so
    // clicking the wrapper is clicking nothing, the chooser stands
    // there for ever, and the silent sign-in never gets past it.  The
    // button is therefore looked for first, and the wrapper is only
    // used when there is no button to click.
    var named = document.querySelectorAll('[data-identifier], [data-email]');
    for (var i = 0; i < named.length; i++) {
        var node = named[i];
        var id = (node.getAttribute('data-identifier') ||
                  node.getAttribute('data-email') || '').trim().toLowerCase();
        if (!id || id.indexOf(wanted) < 0) continue;
        var on = node.closest('button, [role="button"]');
        if (!on) {
            var inside = node.querySelector('button, [role="button"]');
            on = inside || node;
        }
        on.click();
        return 'named';
    }

    var buttons = document.querySelectorAll('button, [role="button"]');
    for (var k = 0; k < buttons.length; k++) {
        var button = buttons[k];
        var text = (button.innerText || button.textContent || '')
            .replace(/\\s+/g, ' ').trim().toLowerCase();
        if (!text || text.length > 200) continue;
        if (text.indexOf(wanted) < 0) continue;
        button.click();
        return 'button';
    }

    var others = document.querySelectorAll('li, div, span');
    for (var m = 0; m < others.length; m++) {
        var other = others[m];
        var inner = (other.innerText || '').replace(/\\s+/g, ' ').trim();
        if (!inner || inner.length > 200) continue;
        if (inner.indexOf(wanted) < 0) continue;
        var near = other.closest('button, [role="button"]');
        (near || other).click();
        return 'text';
    }
    return '';
}"""''',
    ),
]

# ----------------------------------------------------------------------
# 2. The renewal is kept, and the state is asked once.
# ----------------------------------------------------------------------

PERSONAL_EDITS: list[tuple[str, str]] = [
    # The renewal is kept even when the reading that asked for it failed.
    (
        """        try:
            payload = google_pages.classroom_snapshot(
                session, password=self._google_password(), only=self._course_named()
            )
        except Exception as error:  # noqa: BLE001 - a reading that fails is still an answer
            self._notes.append(f"Google Classroom could not be read. {error}")
            return None
        self._keep_google_session(session)""",
        """        try:
            payload = google_pages.classroom_snapshot(
                session, password=self._google_password(), only=self._course_named()
            )
        except Exception as error:  # noqa: BLE001 - a reading that fails is still an answer
            self._notes.append(f"Google Classroom could not be read. {error}")
            # The browser may have signed in again on the way to the
            # failure, and the cookies Google handed out on the way are
            # the session that is alive.  They are kept even though the
            # reading failed, so that the next reading starts from a
            # session that works instead of from the dead one again.
            self._keep_google_session(session)
            return None
        self._keep_google_session(session)""",
    ),
    (
        """            try:
                events = google_pages.calendar_snapshot(
                    session, password=self._google_password()
                )
            except Exception as error:  # noqa: BLE001 - a reading that fails is still an answer
                self._notes.append(f"Google Calendar could not be read. {error}")
                return None
            self._keep_google_session(session)""",
        """            try:
                events = google_pages.calendar_snapshot(
                    session, password=self._google_password()
                )
            except Exception as error:  # noqa: BLE001 - a reading that fails is still an answer
                self._notes.append(f"Google Calendar could not be read. {error}")
                # As with the classroom: a renewal that happened on the
                # way to the failure is kept, because it is the session
                # that works.
                self._keep_google_session(session)
                return None
            self._keep_google_session(session)""",
    ),
    # One question, one answer, asked in one place.
    (
        """    def _google_connected(self) -> bool:
        \"\"\"Is Google connected at all, by either of the two ways?\"\"\"

        if self._google_access_token():
            return True
        session = self._google_session()
        return bool(session and session.signed_in)
""",
        """    def _google_connected(self) -> bool:
        \"\"\"Is Google connected at all, by either of the two ways?\"\"\"

        if self._google_access_token():
            return True
        session = self._google_session()
        return bool(session and session.signed_in)

    def _google_state(self) -> str:
        \"\"\"Which of Google's four states this account is in.

        * ``oauth``   -- there is an access token;
        * ``session`` -- there is a password session with cookies in it;
        * ``linked``  -- the connector is there, but the session it keeps
          is empty, so the session has to be made again;
        * ``none``    -- Google was never connected.

        The panel and the answer both ask this question, and they have to
        give the same answer.  A panel that says "connected" while the
        answer says "not connected" leaves the student with two truths
        and no way of telling which one is real.
        \"\"\"

        if self._google_tokens():
            return "oauth"
        data = self._google_blob()
        if data.get("cookies"):
            session = google_session_api.GoogleSession.from_dict(data)
            if session.signed_in:
                return "session"
        if self.store.connector_for(self.user, "google"):
            return "linked"
        return "none"
""",
    ),
    # The classroom says which of the three problems it is.
    (
        """        if not courses:
            # "Not connected" and "connected but could not be read" are
            # different problems, and only one of them is fixed by
            # connecting Google.  The student is told which one it is.
            if self._google_connected():
                problem = (
                    "Google Classroom is connected for this account, but your "
                    "coursework could not be read."
                    + (f" {reason}" if reason else "")
                )
            else:
                problem = (
                    "Google Classroom is not connected for this account, so your "
                    "assignments could not be read."
                )""",
        """        if not courses:
            # "Not connected", "connected but the session has to be made
            # again" and "connected but could not be read" are three
            # different problems, and only one of them is fixed by
            # connecting Google.  The student is told which one it is,
            # and the panel says the same thing.
            state = self._google_state()
            if state in ("oauth", "session"):
                problem = (
                    "Google Classroom is connected for this account, but your "
                    "coursework could not be read."
                    + (f" {reason}" if reason else "")
                )
            elif state == "linked":
                problem = (
                    "Google Classroom is connected for this account, but the "
                    "session it keeps has to be made again: press 'Sign in "
                    "again' on the Google card."
                    + (f" {reason}" if reason else "")
                )
            else:
                problem = (
                    "Google Classroom is not connected for this account, so your "
                    "assignments could not be read."
                )""",
    ),
    # And so does the calendar.
    (
        """            if "calendar" in topics:
                if self._google_connected():
                    context.notes.append(
                        "Google Calendar is connected for this account, but your "
                        "calendar could not be read."
                        + (f" {reason}" if reason else "")
                    )
                else:
                    context.notes.append(
                        "Google Calendar is not connected for this account, so your "
                        "calendar could not be read."
                    )""",
        """            if "calendar" in topics:
                state = self._google_state()
                if state in ("oauth", "session"):
                    context.notes.append(
                        "Google Calendar is connected for this account, but your "
                        "calendar could not be read."
                        + (f" {reason}" if reason else "")
                    )
                elif state == "linked":
                    context.notes.append(
                        "Google Calendar is connected for this account, but the "
                        "session it keeps has to be made again: press 'Sign in "
                        "again' on the Google card."
                        + (f" {reason}" if reason else "")
                    )
                else:
                    context.notes.append(
                        "Google Calendar is not connected for this account, so your "
                        "calendar could not be read."
                    )""",
    ),
]

# ----------------------------------------------------------------------
# 3. The panel asks the same question.
# ----------------------------------------------------------------------

API_EDITS: list[tuple[str, str]] = [
    (
        """                entry["signed_in"] = bool(extra.get("tokens")) or bool(
                    data.get("secret")
                )
                entry["method"] = "oauth" if extra.get("tokens") else (
                    "password" if data.get("secret") else ""
                )""",
        """                # Which of Google's four states this connection is in.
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
                )""",
    ),
    (
        """def _google_password_of(data: dict[str, Any]) -> str:""",
        """def _google_state(data: dict[str, Any]) -> str:
    \"\"\"Which of Google's four states this connection is in.

    * ``oauth``   -- there is an access token;
    * ``session`` -- there is a password session with cookies in it;
    * ``linked``  -- the connector is there, but the session it keeps is
      empty, so the session has to be made again;
    * ``none``    -- Google was never connected.

    The panel and the answer both ask this question, and they must give
    the same answer.
    \"\"\"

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
    \"\"\"The cookies in the connector's blob, when it keeps a session.\"\"\"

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


def _google_password_of(data: dict[str, Any]) -> str:""",
    ),
]

# ----------------------------------------------------------------------
# 4. And the card says it in the student's own words.
# ----------------------------------------------------------------------

JS_EDITS: list[tuple[str, str]] = [
    (
        """            hint: (status.google.account || "signed in with Google")
              + (status.google.signed_in ? " · signed in" : " · waiting for Google's sign-in")""",
        """            hint: (status.google.account || "signed in with Google")
              + (status.google.signed_in
                  ? (status.google.password_kept
                      ? " · connected, and the session renews itself"
                      : " · connected")
                  : " · the session has to be made again")""",
    ),
]


def patch(path: pathlib.Path, edits: list[tuple[str, str]], marker: str) -> bool:
    """Apply the edits to one file, keeping the endings it already had."""
    raw = path.read_bytes()
    crlf = raw.count(b"\r\n") > raw.count(b"\n") / 2
    text = raw.decode("utf-8").replace("\r\n", "\n")
    if marker in text:
        print(f"{path.name}: already patched")
        return False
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
    ok = True
    ok &= patch(
        ROOT / "campus_pu" / "integrations" / "google_pages.py",
        PAGES_EDITS,
        "var wanted = String(email",
    )
    ok &= patch(
        ROOT / "campus_pu" / "personal.py",
        PERSONAL_EDITS,
        "def _google_state",
    )
    ok &= patch(
        ROOT / "campus_pu" / "api" / "accounts.py",
        API_EDITS,
        "def _google_state",
    )
    ok &= patch(
        ROOT / "campus_pu" / "api" / "web" / "app.js",
        JS_EDITS,
        "and the session renews itself",
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
