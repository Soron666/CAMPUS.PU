"""The password in front of the service, for when it is not on this machine.

On this machine the service listens on the loopback address and nothing
outside it can be reached, so there is nothing to lock: ``/knowledge/
upload``, ``/corrections`` and ``PUT /settings/llm`` ask for no sign-in,
and that is fine because the only person who can reach them is the
student sitting at the keyboard.

On a LAN or on a server it is not fine.  Anybody who can reach the
service can teach it something, correct it, or point it at a different
model, and the corpus and the answers are the university's and the
student's own.  So a service that is exposed is exposed **behind a
password**.

How the password is given
-------------------------

Two ways, and both are there for a reason:

* **A header**, ``X-Campus-PU-Password``.  This is for scripts and for
  the command line -- a test, a monitoring check, ``curl``.  It is
  checked on every request.
* **A cookie**, ``campus_pu_access``.  This is for the browser.  The
  page asks for the password once, sends it in the header, and the
  service answers with a cookie that says "this browser has been let
  in".  The password itself is never put in the cookie and never sent
  back to the browser.

What is *not* behind the password
---------------------------------

* ``/health``.  A monitoring check has to be able to ask whether the
  service is alive without knowing the password, and the answer says
  nothing the caller did not already know.
* ``/`` and the static files.  The page has to load, or there is
  nothing to ask the password with.
* The **WhatsApp webhook**.  Meta posts to it from the internet, and
  Meta cannot be given a password.  It has its own check: the
  handshake is refused unless the verification token matches, and a
  delivery is only stored for a business number somebody here
  connected.

Everything else -- every answer, every upload, every change to the
settings -- is behind the password.

How the comparison is made
--------------------------

With :func:`hmac.compare_digest`, so that the time it takes to say no
does not depend on how much of the password was right.  A password that
is checked one character at a time, with an early exit, leaks its own
length through the clock.
"""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
from typing import Iterable
from urllib.parse import urlsplit

#: The header the password may be carried in.
HEADER = "X-Campus-PU-Password"

#: The cookie the service gives the browser once the password is right.
COOKIE = "campus_pu_access"

#: The paths that are answered without the password, and why.
#:
#: ``/health`` is a liveness check.  ``/`` and ``/static/`` are the
#: page, which has to load so the password can be asked for at all.
#: ``/access`` is the door itself: it is asked for the password, so it
#: cannot be behind one -- it checks the password itself instead.
#: The WhatsApp webhook is Meta's own callback -- it has its own
#: verification token and cannot be given a password.
OPEN_PATHS = frozenset(
    {
        "/health",
        "/",
        "/static",
        "/access",
        "/whatsapp/webhook",
    }
)


def is_open_path(path: str) -> bool:
    """Is this path answered without the password?

    The static files are under ``/static/``, so the prefix is checked
    as well as the exact path.
    """

    if path in OPEN_PATHS:
        return True
    return path.startswith("/static/")


#: Methods that change nothing, so another site asking is harmless.
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def why_the_browser_request_is_refused(request, password: str) -> str:
    """Why a request made through a browser must be refused, or "".

    Listening on the loopback address does not stop a web page the
    student has open from posting to it.  Two checks close that:

    * with no password, the ``Host`` must be ``localhost`` (or a
      reserved ``.localhost`` name) or a loopback IP. Arbitrary
      single-label names and non-loopback IPs are not trusted: DNS can
      re-point them at this machine.
    * a request that changes something must not come from another
      origin.  Scripts and ``curl`` send no ``Origin`` and are unaffected.
    """

    path = request.url.path
    if path == "/whatsapp/webhook":
        return ""
    host = request.headers.get("host", "")
    if not password:
        try:
            name = (urlsplit("//" + host).hostname or "").rstrip(".").lower()
        except ValueError:
            name = ""
        is_localhost = name == "localhost" or name.endswith(".localhost")
        try:
            is_loopback_ip = ipaddress.ip_address(name).is_loopback
        except ValueError:
            is_loopback_ip = False
        if not (is_localhost or is_loopback_ip):
            return "This service only answers to its own address."
    origin = request.headers.get("origin")
    if origin and request.method not in SAFE_METHODS:
        if urlsplit(origin).netloc.lower() != host.lower():
            return "A request from another website was refused."
    return ""


def password_is_right(given: str, expected: str) -> bool:
    """Is ``given`` the password?

    The comparison is in constant time, so a wrong password does not
    take a different amount of time depending on how much of it was
    right.
    """

    if not expected:
        # No password is set, so there is nothing to be right about.
        return True
    if not given:
        return False
    return hmac.compare_digest(given.encode("utf-8"), expected.encode("utf-8"))


def the_token_for(password: str) -> str:
    """The cookie value for this password.

    It is **not** the password.  It is derived from it, so a cookie
    that somebody picks up on the machine is not the password itself
    and cannot be typed back in to get at the service in another way.
    It is still a bearer credential -- whoever has it is let in -- but
    that is what a cookie is, and the alternative (the password in
    clear text in a file on disk) is worse.

    It is derived rather than random, so that the cookie survives a
    restart of the service: a student who is asked for the password
    again because the service was restarted would think it was broken.
    """

    if not password:
        return ""
    return hmac.new(
        password.encode("utf-8"), b"campus-pu-access", hashlib.sha256
    ).hexdigest()


def the_password_in(request) -> str:
    """The password this request carries in the header.

    The cookie is not the password, so it is not read here -- it is
    checked against the token instead.
    """

    return request.headers.get(HEADER, "")


def the_request_carries_the_password(request, password: str) -> bool:
    """Does this request carry the password, in the header or the cookie?

    This is the question the door asks, and it is asked about the
    request itself rather than about its path -- so it is the same
    question for ``/access``, which is a door and therefore cannot be
    behind one.
    """

    if not password:
        return True

    given = the_password_in(request)
    if given and password_is_right(given, password):
        return True

    cookie = request.cookies.get(COOKIE, "")
    if cookie and password_is_right(cookie, the_token_for(password)):
        return True

    return False


def the_request_is_allowed(request, password: str) -> bool:
    """May this request through?

    A request is allowed when it carries the password in the header, or
    when it carries the cookie that says it was let in, or when it is
    for a path that is not behind the password.
    """

    if not password:
        # The service is not behind a password, so it is not behind a
        # gate either.
        return True
    if is_open_path(request.url.path):
        return True
    return the_request_carries_the_password(request, password)


def the_paths_that_are_locked(paths: Iterable[str], password: str) -> list[str]:
    """The paths of these that would be refused.

    This is for the command line, which says what is behind the
    password before it starts the service.
    """

    if not password:
        return []
    return sorted(path for path in paths if not is_open_path(path))
