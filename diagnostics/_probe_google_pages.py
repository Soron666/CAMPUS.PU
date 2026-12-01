"""What does Google actually send back?

The session is signed in, but the Classroom and Calendar pages do not
carry the data blob the reader looks for.  This fetches both pages the
way the reader does and prints what came back: the status, where the
request ended up, whether the page is a sign-in wall, and which data
markers are in it.

The body is printed only as far as it is needed to see the shape, and
no cookie is ever printed.
"""

from __future__ import annotations

import http.cookiejar
import pathlib
import re
import sys
import urllib.parse
import urllib.request

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

from campus_pu.accounts import AccountStore  # noqa: E402
from campus_pu.config import Settings  # noqa: E402
from campus_pu.integrations import google_session as gs  # noqa: E402


def look(session, url: str, label: str) -> None:
    host = urllib.parse.urlparse(url).hostname or ""
    headers = {
        "User-Agent": gs.USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    cookie = session.cookie_header(host)
    if cookie:
        headers["Cookie"] = cookie
    print()
    print("=" * 70)
    print(label, "->", url)
    print("  cookie names sent:", len([c for c in cookie.split("; ") if c]))
    request = urllib.request.Request(url, headers=headers)
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    try:
        with opener.open(request, timeout=30) as response:
            body = response.read().decode("utf-8", errors="replace")
            print("  status:", response.status)
            print("  ended at:", response.geturl())
    except Exception as error:  # noqa: BLE001 - the point is to see it
        print("  !! the request failed:", type(error).__name__, error)
        return
    print("  body length:", len(body))
    title = re.search(r"<title[^>]*>(.*?)</title>", body, re.S | re.I)
    print("  title:", (title.group(1).strip()[:120] if title else "(none)"))
    for marker in (
        "_DR_initial_",
        "AF_initDataCallback",
        "AF_initDataKey",
        "window._DR_",
        "ds:",
        "signin",
        "accounts.google.com",
        "ServiceLogin",
        "consent",
        "Sorry",
    ):
        print("  %-22s %s" % (marker + ":", marker in body))
    scripts = re.findall(r'<script[^>]*id="([^"]+)"', body)
    print("  script tags with an id:", scripts[:12])
    # The first thing after the head is usually the most telling.
    print("  --- the first 600 characters of the body ---")
    print(body[:600])


def main() -> int:
    # The accounts live in one place on the machine now, and the running
    # service reads that place -- so the session is started **there**, or
    # the service is asked as a stranger.
    settings = Settings.from_env()
    store = AccountStore(
        pathlib.Path(settings.accounts_db),
        master_key=pathlib.Path(settings.accounts_key),
    )
    from campus_pu.personal import PersonalResolver

    for user in store.list_users():
        if not store.connector_for(user, "google"):
            continue
        resolver = PersonalResolver(account_store=store, user=user, settings=settings)
        session = resolver._google_session()
        if not session:
            print("no session for", user.email)
            continue
        print("#" * 70)
        print("account:", user.email)
        print("cookie names in the session:", sorted({c.get("name", "") for c in session.cookies}))
        look(session, gs.CLASSROOM_URL, "CLASSROOM")
        look(session, gs.CALENDAR_URL, "CALENDAR")
    store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
