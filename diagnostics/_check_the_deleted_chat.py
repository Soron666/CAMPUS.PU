"""Does a deleted chat stay deleted on the live service?

The student judges CAMPUS.PU by eye, so the fault is looked at in the
running service rather than only in a test.

Three things are checked:

* **the ordinary delete** -- a chat is asked for, it appears in the
  sidebar, it is deleted from there with the button in the sidebar, the
  page is opened again, and the chat must not come back;
* **the answer that is on its way** -- the real shape of the fault: the
  chat is made, a follow-up is asked in it, and the chat is deleted
  *while that answer is still being written*.  When the answer arrives
  it must not put the chat back -- neither in the list the service
  keeps, nor in the list the browser keeps, because the browser has one
  of its own.  The delete is made with the button in the sidebar,
  which is what the student does;
* **the list in the browser** -- checked after the late answer, because
  a chat the student deleted must not reappear in front of them.

Three details about the timing and the naming.  The chat's answer
arrives as a stream of events, and the stream is watched from the
network: the response arriving is the answer starting.  A chat only
appears in the sidebar when its answer arrives, so the chat that is
deleted while an answer is on its way has to be a chat that was already
there -- which is why a **follow-up** is asked in it.  And the question
is one that cannot collide with a chat the student already has, because
the chat is found by its title and a title that is already there would
be deleted instead -- so it is a question the corpus answers, with a
token at the end of it that makes the title its own.

The answer is waited for with the clock and not with the network: the
browser stops the request when the chat is deleted -- that is the
point -- and a request that was stopped on purpose never finishes in
the eyes of the browser, so waiting for it to finish would wait for
ever.

Usage:
    "C:\\Users\\Rasel-HR\\Desktop\\CAMPUS.PU (7)\\CAMPUS.PU\\.venv\\Scripts\\python.exe" ^
        diagnostics\\_check_the_deleted_chat.py [out-folder]
"""

from __future__ import annotations

import pathlib
import sys
import tempfile
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

BASE = "http://127.0.0.1:8077"
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from find_the_local_account import the_student_account

STUDENT = the_student_account()

# A question the corpus answers, with a token at the end of it that
# makes the title of the chat its own -- the student must not already
# have a chat with this title, or the wrong chat would be deleted.
MARK = "what is the credit distribution of the BSc in CSE programme in 2189"
FOLLOW_UP = "and the tuition fee for the same programme in 2189"

# The waits are time-boxed: the check is about the delete, not about
# how long the model takes.
WAIT_FOR = 90000
# How long the late answer is given to arrive and to try to write the
# chat back.
LATE = 40000


def signed_in_cookie() -> str:
    """A session cookie for the student, made the way the service does it."""

    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings

    settings = Settings.from_env()
    store = AccountStore(
        pathlib.Path(settings.accounts_db), master_key=pathlib.Path(settings.accounts_key)
    )
    try:
        user = store.get_user_by_email(STUDENT)
        if user is None:
            raise SystemExit("the student %s is not in the accounts" % STUDENT)
        return store.start_session(user)
    finally:
        store.close()


def titles(page) -> list:
    return page.evaluate(
        "() => Array.from(document.querySelectorAll('.history-item'))"
        ".map(function (n) { return n.textContent; })"
    )


def delete_the_chat_titled(page, title: str) -> bool:
    """Press the delete button of the chat with this title.

    The chat is found by its title and not by its place in the list: the
    list is long, and pressing the first delete button would delete
    somebody else's chat and prove nothing.
    """

    return page.evaluate(
        """(wanted) => {
            var rows = document.querySelectorAll('.history-row');
            for (var i = 0; i < rows.length; i++) {
                var item = rows[i].querySelector('.history-item');
                if (item && item.textContent.indexOf(wanted) !== -1) {
                    var button = rows[i].querySelector('.history-delete');
                    if (button) { button.click(); return true; }
                }
            }
            return false;
        }""",
        title,
    )


def the_session_of(response) -> str:
    """The chat a request was about.

    The page keeps its state to itself, but the request says which chat
    the question belongs to.
    """

    body = response.request.post_data_json
    if callable(body):
        body = body()
    return (body or {}).get("session_id") or ""


def ask_and_wait(page, question: str):
    """Ask a question and wait for the answer to be **finished**.

    The answer arrives as a stream, so the stream is watched: the
    response arriving is the answer starting, and the response
    finishing is the answer being over.  The response is returned, so
    that the caller can see which chat the question belonged to.
    """

    with page.expect_response(
        lambda r: r.url.endswith("/chat"), timeout=WAIT_FOR
    ) as info:
        page.type("#input", question, delay=15)
        page.keyboard.press("Enter")
    response = info.value
    response.finished()
    page.wait_for_timeout(1500)
    return response


def main() -> int:
    folder = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(tempfile.gettempdir())
    folder.mkdir(parents=True, exist_ok=True)

    session = signed_in_cookie()
    print("signed in as", STUDENT)

    from playwright.sync_api import sync_playwright

    failures: list = []

    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(viewport={"width": 1180, "height": 1000})
        page = context.new_page()
        page.set_default_timeout(WAIT_FOR)
        page.goto(BASE + "/", wait_until="domcontentloaded")
        page.context.add_cookies(
            [
                {
                    "name": "campus_pu_session",
                    "value": session,
                    "domain": "127.0.0.1",
                    "path": "/",
                }
            ]
        )
        page.goto(BASE + "/", wait_until="domcontentloaded")
        page.wait_for_timeout(3000)

        # ── the ordinary delete, through the sidebar ────────────────
        ask_and_wait(page, MARK + "?")
        in_the_sidebar = MARK in " | ".join(titles(page))
        print("the chat is in the sidebar:", in_the_sidebar)
        if not in_the_sidebar:
            failures.append("the chat did not appear in the sidebar")

        if not delete_the_chat_titled(page, MARK):
            failures.append("there was no delete button for the chat")
        page.wait_for_timeout(2000)

        left = " | ".join(titles(page))
        print("the chat is still in the sidebar:", MARK in left)
        if MARK in left:
            failures.append("the chat was still in the sidebar after the delete")
        page.screenshot(path=str(folder / "the-chat-after-the-delete.png"))

        # ── and after the page is opened again ──────────────────────
        # The page is opened again rather than reloaded: a reload waits
        # for the old page to let go, and a page that still has a
        # request on its way can take a long time to do that.
        page.goto(BASE + "/", wait_until="domcontentloaded")
        page.wait_for_timeout(4000)
        after_reload = " | ".join(titles(page))
        print("the chat came back after the page was opened again:", MARK in after_reload)
        if MARK in after_reload:
            failures.append("the chat came back after the page was opened again")
        page.screenshot(path=str(folder / "the-chat-after-the-reload.png"))

        # ── the answer that is on its way ────────────────────────────
        # The chat is made first, so it is in the sidebar; then a
        # follow-up is asked in it, and the chat is deleted while that
        # answer is still being written.
        answer = ask_and_wait(page, MARK + "?")
        if MARK not in " | ".join(titles(page)):
            failures.append("the chat did not come back for the second question")

        the_session = the_session_of(answer)
        print("the chat the question belongs to:", the_session)

        with page.expect_response(
            lambda r: r.url.endswith("/chat"), timeout=WAIT_FOR
        ) as info:
            page.type("#input", FOLLOW_UP, delay=15)
            page.keyboard.press("Enter")
        info.value
        started = time.time()

        # The delete is made with the button in the sidebar, which is
        # what the student does.
        pressed = delete_the_chat_titled(page, MARK)
        print("the delete was pressed while the answer was writing:", pressed)
        if not pressed:
            failures.append("there was no chat to delete while the answer was writing")
        page.wait_for_timeout(1500)

        # Now let the answer arrive -- and try to write the chat back.
        page.wait_for_timeout(LATE)
        elapsed = time.time() - started
        print("%.0f s were given to the late answer" % elapsed)

        # The service is asked what it kept.  A chat that the late
        # answer wrote back would have its turn here.
        kept = page.evaluate(
            """(id) => fetch('/chat/history?session_id=' + encodeURIComponent(id))
                .then(function (r) { return r.json(); })
                .catch(function () { return { turns: [] }; })""",
            the_session,
        )
        print("the turns the service kept for the deleted chat:", len(kept.get("turns") or []))
        if kept.get("turns"):
            failures.append(
                "the answer that was on its way wrote the deleted chat back: %s"
                % kept.get("turns")
            )

        listed = page.evaluate(
            """() => fetch('/chat/conversations')
                .then(function (r) { return r.json(); })
                .catch(function () { return { conversations: [] }; })"""
        )
        ids = [c.get("id") for c in (listed.get("conversations") or [])]
        print("the deleted chat is in the list:", the_session in ids)
        if the_session in ids:
            failures.append("the deleted chat is in the list of conversations")

        # And the list in the browser, which has one of its own.
        in_the_browser = MARK in " | ".join(titles(page))
        print("the deleted chat is in the sidebar:", in_the_browser)
        if in_the_browser:
            failures.append("the late answer put the deleted chat back in the sidebar")
        page.screenshot(path=str(folder / "the-chat-after-the-late-answer.png"))

        browser.close()

    if failures:
        print("")
        for failure in failures:
            print("FAILED:", failure)
        return 1
    print("")
    print(
        "the deleted chat stayed deleted: in the sidebar, after the page was "
        "opened again, and after a late answer"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
