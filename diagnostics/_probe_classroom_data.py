"""What is inside the Classroom page's data chunks?

The page answers 200 with the student's own Classroom, but the data is
in the ``AF_initDataCallback`` chunks rather than in the old
``_DR_initial_`` blob the reader looks for.  This takes the page apart
so the new parser can be written against the real data: the keys of
each chunk, and the shapes that look like a course.
"""

from __future__ import annotations

import http.cookiejar
import json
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
from campus_pu.integrations.google_session import _balanced_json  # noqa: E402


def fetch(session, url: str) -> str:
    host = urllib.parse.urlparse(url).hostname or ""
    headers = {
        "User-Agent": gs.USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    cookie = session.cookie_header(host)
    if cookie:
        headers["Cookie"] = cookie
    request = urllib.request.Request(url, headers=headers)
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    with opener.open(request, timeout=30) as response:
        return response.read().decode("utf-8", errors="replace")


def chunks(body: str):
    """Every AF_initDataCallback chunk, parsed."""

    for match in re.finditer(r"AF_initDataCallback\s*\(", body):
        start = match.end()
        raw = _balanced_json(body, start)
        if raw is None:
            continue
        try:
            parsed = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            continue
        if isinstance(parsed, list) and parsed:
            head = parsed[0]
            if isinstance(head, dict):
                yield head.get("key", ""), head.get("hash", ""), parsed[1]


def walk(node):
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from walk(value)
    elif isinstance(node, list):
        for value in node:
            yield from walk(value)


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
            continue
        body = fetch(session, gs.CLASSROOM_URL)
        print("#" * 70)
        print("account:", user.email, "page length", len(body))

        found = 0
        for key, digest, data in chunks(body):
            nodes = list(walk(data))
            print()
            print("chunk key:", key, " hash:", str(digest)[:12], " nodes:", len(nodes))
            for node in nodes:
                identifier = str(node.get("id", "") or "")
                title = str(node.get("name", "") or node.get("title", "") or "")
                if not identifier or not title:
                    continue
                if not (
                    node.get("courseId")
                    or node.get("section")
                    or node.get("alternateLink")
                    or node.get("teacherFolder")
                    or node.get("courseWork")
                ):
                    continue
                print("  COURSE:", identifier, "|", title, "|", sorted(node.keys())[:14])
                found += 1
                if found > 12:
                    break
            if found > 12:
                break

        if not found:
            print()
            print("  no course-shaped node found.  The keys that are there:")
            keys_seen = {}
            for key, digest, data in chunks(body):
                for node in walk(data):
                    for name in node.keys():
                        keys_seen[name] = keys_seen.get(name, 0) + 1
            for name, count in sorted(keys_seen.items(), key=lambda kv: -kv[1])[:45]:
                print("    %-34s %d" % (name, count))
    store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
