"""The student's own Google pages, read in a browser.

A password session is a browser session.  Google's web apps draw
themselves with JavaScript: the Classroom home page is a shell that
fills itself in once the page has loaded, and the Calendar is a grid
that is drawn after the fact.  A request that only downloads the HTML
gets the shell and none of the student's data in it, and a program
that reads only that has to tell a student who connected Google an
hour ago that "Google Classroom is not connected".

So the reading is done the way the student did it: in a browser, with
the session's own cookies, and the page is read once it has filled
itself in.  The OAuth path is left alone -- when a client id was
configured the API is quicker, and it is already right.

What is read here:

* **the classrooms** -- a card carries the course id in
  ``data-course-id``, and the heading of a card is the name and the
  section together;
* **the coursework** -- the Classwork tab has a URL of its own
  (``/w/<course>/t/all``), so the reader goes straight there rather
  than clicking its way in;
* **the calendar** -- the calendar's own private feed, which the
  calendar's settings page shows as a readonly field.  A feed is
  plain text and a grid of coloured chips is not, and the answer the
  student gets is the same either way.
"""

from __future__ import annotations

import base64
import json
import re
import time
from typing import Any, Iterator

from .google import GoogleError

#: The Classroom's home page.
CLASSROOM_HOME = "https://classroom.google.com/"
#: The one thing the student can do when Google wants the password
#: again.  It is in the note that goes with the failure, and the
#: answerer looks for it so that it knows whether an answer already
#: carries the instruction or has to be given the note.
SIGN_IN_AGAIN = "Sign in again"
#: The Classwork tab of one course.  The id in the link is the base64
#: of the course id without padding, which is how Google writes it.
CLASSROOM_WORK = "https://classroom.google.com/w/{course}/t/all"
#: The **Stream** of one course: what the teacher posted, and when.
#: This is the page a course's syllabus and its exam suggestions live on,
#: and the classwork tab does not hold them -- the course the student was
#: looking at had "CSE437 Final Exam Syllabus and Suggestions" in its
#: stream and nothing of the sort in its coursework.
CLASSROOM_STREAM = "https://classroom.google.com/u/0/c/{course}"
#: The calendar, and the settings page that shows its private feed.
CALENDAR_HOME = "https://calendar.google.com/calendar/u/0/r"
CALENDAR_SETTINGS = "https://calendar.google.com/calendar/u/0/settings/list"

#: The things a page is waited **for**, rather than waited out.  Each
#: one is the element the reading is made of, so a page that has drawn
#: it can be read at once.
COURSE_CARD = "li[data-course-id]"
WORK_ITEM = "li[data-stream-item-id]"
STREAM_ITEM = "div[data-stream-item-id]"

#: How long a page is given to draw itself.  Classroom draws itself
#: from a call it makes after the page has loaded, so a reader that
#: looks too early sees an empty classroom and calls it an empty
#: account.
SETTLE_MS = 9000

#: The moment a page is given after the thing it is read for has
#: appeared.  The container is there before the list inside it is
#: drawn, so the reading waits for the content and not only for the
#: frame.
AFTER_CONTENT_MS = 1500

#: Google sends every browser here to check its cookies before it loads
#: the page it was asked for.  It is a step of the journey and not a
#: wall: the page comes back after it.  A reader that reads the address
#: while the check is still running sees an address on
#: ``accounts.google.com`` and declares the session over -- while the
#: calendar behind that address is drawn, with the student's own events
#: in it.
CHECK_COOKIE = "/CheckCookie"

#: The parts of an address that mean Google is asking to sign in.
_SIGN_IN_PARTS = ("/signin", "/servicelogin", "/challenge")

#: The form fields of Google's sign-in, in the order it asks for them.
_PASSWORD_FIELDS = ('input[type="password"]', 'input[name="passwd"]', "#password input")
_EMAIL_FIELDS = ('input[name="Email"]', 'input[type="email"]')
_NEXT_BUTTONS = ("#passwordNext", "button[type=submit]", "#signIn")

#: Picking the account on Google's "choose an account" page.  The tile
#: carries the address in its text, and sometimes in an attribute, and
#: it is clicked by whichever of the two is there: the page has changed
#: its markup more than once, and a reader that only knows one shape of
#: it stops working when Google changes the other.
_PICK_ACCOUNT_JS = r"""(email) => {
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
            .replace(/\s+/g, ' ').trim().toLowerCase();
        if (!text || text.length > 200) continue;
        if (text.indexOf(wanted) < 0) continue;
        button.click();
        return 'button';
    }

    var others = document.querySelectorAll('li, div, span');
    for (var m = 0; m < others.length; m++) {
        var other = others[m];
        var inner = (other.innerText || '').replace(/\s+/g, ' ').trim();
        if (!inner || inner.length > 200) continue;
        if (inner.indexOf(wanted) < 0) continue;
        var near = other.closest('button, [role="button"]');
        (near || other).click();
        return 'text';
    }
    return '';
}"""

#: Clicking the button that says "Next" or "Continue".  Google shows
#: one of those on some of the steps of a sign-in -- "Verify it's you",
#: for instance -- where there is nothing to fill in.
_PRESS_NEXT_JS = r"""() => {
    var buttons = document.querySelectorAll('button, [role="button"]');
    for (var i = 0; i < buttons.length; i++) {
        var text = (buttons[i].innerText || '').replace(/\s+/g, ' ').trim().toLowerCase();
        if (text === 'next' || text === 'continue') {
            buttons[i].click();
            return text;
        }
    }
    return '';
}"""

#: The sentences Google puts in every card of every course.  They are
#: not the teacher, and a reader that mistakes one for a teacher tells
#: the student their teacher is called "Open your work for".
_CARD_NOISE = (
    "open ",
    "work due soon",
    "woohoo",
    "more_vert",
    "class options",
    "loading",
    "move",
    "hide",
    "unenroll",
    "post by ",
    "silence",
    "removes",
    "leave",
    "join another class",
    "more options",
)

#: The words Google puts in front of a piece of coursework: the kind of
#: it is, and then the name of the icon that stands for it.
_WORK_ICONS = (
    "book",
    "assignment",
    "question",
    "announcement",
    "quiz",
    "topic",
    "project",
    "drive",
    "checklist",
    "attachment",
)

#: What the student has done with a piece of coursework.
#:
#: The order matters, and it is the order of the phrases rather than
#: the order of the alphabet: "not turned in" holds "turned in"
#: inside it, and "turned in late" holds it too.  The longer phrase
#: has to be found first, or a work that was never handed in is read
#: as a work that was.
#:
#: "completed" is in the list because that is what the Classwork list
#: writes for work the student has handed in: the chip beside a piece
#: of work reads "Completed Assignment".
_WORK_STATES = (
    "not turned in",
    "turned in late",
    "turned in",
    "completed",
    "missing",
    "graded",
    "late",
    "returned",
    "resubmitted",
    "draft",
    "excused",
)

#: The kinds of piece of work.  The chip says "<state> <kind>" when
#: the student has done something with the work, and only the kind
#: when they have not.
_WORK_KINDS = ("assignment", "question", "material")


def available() -> bool:
    """Is there a browser to read the pages with?"""

    try:
        import playwright.sync_api  # noqa: F401
    except Exception:  # noqa: BLE001 - the import is the test
        return False
    from . import google_browser

    return google_browser.available()


def _encoded(course_id: str) -> str:
    """The course id the way Google writes it in its links."""

    raw = base64.b64encode(str(course_id).encode("utf-8")).decode("ascii")
    return raw.rstrip("=")


def _cookies(session: Any) -> list[dict[str, Any]]:
    """The session's cookies, in the shape a browser wants."""

    cookies: list[dict[str, Any]] = []
    for cookie in getattr(session, "cookies", []) or []:
        expires = float(cookie.get("expires", -1) or -1)
        item: dict[str, Any] = {
            "name": str(cookie.get("name", "")),
            "value": str(cookie.get("value", "")),
            "domain": str(cookie.get("domain", "")),
            "path": str(cookie.get("path", "/") or "/"),
            "secure": bool(cookie.get("secure", False)),
            "httpOnly": bool(cookie.get("http_only", False)),
        }
        if expires > 0:
            item["expires"] = expires
        cookies.append(item)
    return cookies


class _Browser:
    """A browser holding the student's session.

    It is one browser for the whole reading: launching Chrome for each
    course would cost more than the reading itself.

    It carries the student's Google password as well, because a Google
    session is not kept for ever.  Google asks for the password again
    every so often -- the session it hands out is a session, and Google
    checks it -- and a reader that can only say "sign in again" makes
    the student do a job the machine can do: the password is already
    known to the account store, encrypted, so the reader can answer the
    question Google asks and carry on reading.
    """

    def __init__(self, session: Any, password: str = "") -> None:
        self.session = session
        self.password = str(password or "")
        self.email = str(getattr(session, "email", "") or "")
        #: Did the reading have to sign in again to get the page?
        self.repaired = False
        self._driver = None
        self._browser = None
        self.context = None
        self.page = None

    def __enter__(self) -> "_Browser":
        try:
            from playwright.sync_api import sync_playwright
        except Exception as error:  # noqa: BLE001
            raise GoogleError(
                "This machine has no browser to read Google with, so the "
                "student's own pages cannot be read."
            ) from error

        self._driver = sync_playwright().start()
        try:
            self._browser = self._driver.chromium.launch(channel="chrome", headless=True)
        except Exception:  # noqa: BLE001 - Chrome may not be installed
            try:
                self._browser = self._driver.chromium.launch(headless=True)
            except Exception as error:  # noqa: BLE001
                self._driver.stop()
                self._driver = None
                raise GoogleError(
                    "No browser could be started to read Google with."
                ) from error
        self.context = self._browser.new_context(viewport={"width": 1500, "height": 1000})
        self.context.add_cookies(_cookies(self.session))
        self.page = self.context.new_page()
        return self

    def __exit__(self, *_: Any) -> None:
        self._keep_fresh_cookies()
        for closeable in (self.context, self._browser):
            try:
                if closeable is not None:
                    closeable.close()
            except Exception:  # noqa: BLE001 - closing must never be the failure
                pass
        try:
            if self._driver is not None:
                self._driver.stop()
        except Exception:  # noqa: BLE001
            pass

    # -- the session -----------------------------------------------------

    def _keep_fresh_cookies(self) -> None:
        """Keep the cookies the browser ended up with.

        Google's own journey hands out new cookies as it goes, and a
        session that is written down once and never again is a session
        that goes stale.  The cookies are read back out of the browser
        and written into the session, so that what the account store
        keeps is the session that is alive.
        """

        if self.context is None or self.session is None:
            return
        try:
            cookies = self.context.cookies()
        except Exception:  # noqa: BLE001 - a cookie jar that will not open is not fatal
            return
        fresh: list[dict[str, Any]] = []
        for cookie in cookies:
            fresh.append(
                {
                    "name": str(cookie.get("name", "")),
                    "value": str(cookie.get("value", "")),
                    "domain": str(cookie.get("domain", "")),
                    "path": str(cookie.get("path", "/") or "/"),
                    "expires": float(cookie.get("expires", -1) or -1),
                    "secure": bool(cookie.get("secure", False)),
                    "http_only": bool(cookie.get("httpOnly", False)),
                }
            )
        if fresh:
            self.session.cookies = fresh

    # -- the journey -----------------------------------------------------

    def _go(self, url: str, settle: int, wait_for: str = "") -> None:
        """Open a page and let it draw itself."""

        try:
            self.page.goto(url, wait_until="domcontentloaded", timeout=60000)
        except Exception as error:  # noqa: BLE001
            raise GoogleError(f"Google could not be reached: {error}") from error
        self._settle(settle, wait_for)
        self._wait_for_the_journey()

    def _settle(self, settle: int, wait_for: str = "") -> None:
        """Give the page the time it needs to draw -- and no more.

        The old way was to sleep for a fixed nine seconds and hope the
        page had drawn itself by then.  It was right once and wrong
        twice: it cost nine seconds on every page even when the page
        was ready in one, and it read a half-drawn page when the page
        was slow.

        So the page is waited **for**: the thing the page is read for is
        the thing that is waited on, and the reading goes on as soon as
        it is there.  A page that never shows it falls back to the old
        sleep, because a slow page is still better read late than read
        empty.
        """

        if not wait_for:
            self.page.wait_for_timeout(settle)
            return
        started = time.monotonic()
        try:
            self.page.wait_for_selector(wait_for, timeout=settle, state="attached")
        except Exception:  # noqa: BLE001 - a page that never shows it is read on the clock
            # It never showed up: wait out what is left of the settle, so
            # a slow page is read late rather than read empty, and a fast
            # one is not paid for twice.
            left = settle - int((time.monotonic() - started) * 1000)
            if left > 0:
                self.page.wait_for_timeout(left)
            return
        # The container is there; the list inside it is drawn a beat
        # later, so a short moment is given for the content itself.
        self.page.wait_for_timeout(AFTER_CONTENT_MS)

    def _wait_for_the_journey(self) -> None:
        """Let Google finish getting where it is going.

        Google checks its cookies and picks its account on the way to
        a page, and the address is on ``accounts.google.com`` while it
        does it.  Reading the address in that moment says the session
        is over when it is not, so the journey is given a moment to
        end: when the address stops moving, this is where it ends.
        """

        address = str(self.page.url)
        if "accounts.google.com" not in address:
            return
        for _ in range(8):
            self.page.wait_for_timeout(800)
            current = str(self.page.url)
            if current == address:
                return
            address = current

    def _at_a_sign_in(self) -> bool:
        """Is Google asking to sign in?

        The address says so when Google says so, and the form says so
        when the form is there: Google serves its sign-in from
        ``accounts.google.com`` and the path of it is not always the
        one that says "signin".
        """

        address = str(self.page.url)
        if CHECK_COOKIE in address:
            return False
        if any(part in address for part in _SIGN_IN_PARTS) or "ServiceLogin" in address:
            return True
        try:
            return bool(self.page.query_selector('input[type="password"]'))
        except Exception:  # noqa: BLE001 - a page that will not answer is not a sign-in
            return False

    def open(self, url: str, settle: int = SETTLE_MS, wait_for: str = "") -> bool:
        """Open a page and let it draw itself.

        A page that answers with a sign-in wall is not a page with the
        student's data in it.  But Google puts a sign-in in front of a
        session that is merely old, and it asks for the password
        again; the password is answered here, because the student
        should not have to do it twice.

        ``wait_for`` is the thing the page is read for.  Waiting for it
        is what makes a live reading affordable: a page that is ready
        in a second is read in a second, and not in nine.
        """

        self._go(url, settle, wait_for)
        if not self._at_a_sign_in():
            return True
        if self._answer_google():
            self.repaired = True
            self._go(url, settle, wait_for)
            if not self._at_a_sign_in():
                return True
        raise GoogleError(self._sign_in_message())

    def _answer_google(self) -> bool:
        """Answer what Google asks for, the way the student would.

        Google asks in two steps: which account, and then the
        password.  Both are answered from what the account store
        already holds, and the browser goes back to the page it was
        asked for.
        """

        if not self.password:
            return False
        for _ in range(6):
            if not self._at_a_sign_in():
                return True
            if not self._answer_one_step():
                return False
        return not self._at_a_sign_in()

    def _answer_one_step(self) -> bool:
        """Answer one step of Google's sign-in: the password, or the account.

        **The password comes first.**  A page with a password box on it
        is a page that wants the password, and nothing else on it is an
        answer to that: the address is still in a corner of the password
        page, so a reader that looks for the account first finds
        "something with the address on it", clicks it, and goes back to
        the beginning of the step -- four times over, while the
        password it already had sat in the account store.

        So the password is answered first, and the account is only picked
        on a page that has no password box on it, which is what the
        account chooser is.
        """

        page = self.page

        # The password.
        password_field = None
        for selector in _PASSWORD_FIELDS:
            try:
                password_field = page.query_selector(selector)
            except Exception:  # noqa: BLE001
                password_field = None
            if password_field is not None:
                break
        if password_field is not None:
            try:
                # A password box that cannot be seen is not a box that
                # is being asked for.  A box that cannot say whether it
                # is seen is taken as seen: the reader is here to answer
                # the page, and a page that will not say is not a page
                # to be argued with.
                if password_field.is_visible() is False:
                    password_field = None
            except Exception:  # noqa: BLE001 - a box that will not say is a box that is there
                pass
        if password_field is not None:
            try:
                password_field.fill(self.password)
            except Exception:  # noqa: BLE001
                return False
            for selector in _NEXT_BUTTONS:
                try:
                    button = page.query_selector(selector)
                except Exception:  # noqa: BLE001
                    button = None
                if button is None:
                    continue
                try:
                    button.click()
                    page.wait_for_timeout(3500)
                    return True
                except Exception:  # noqa: BLE001
                    continue
            # Google's button is sometimes an id and sometimes a button
            # that only says "Next".  It is the same button with a
            # different name, and the name is the part that changes.
            try:
                pressed = str(page.evaluate(_PRESS_NEXT_JS) or "")
            except Exception:  # noqa: BLE001
                pressed = ""
            if pressed:
                page.wait_for_timeout(3500)
                return True
            try:
                password_field.press("Enter")
                page.wait_for_timeout(3500)
                return True
            except Exception:  # noqa: BLE001
                return False

        # Which account: the account is known, so it is picked.  This is
        # only reached on a page with no password box on it.
        if self.email:
            try:
                picked = str(page.evaluate(_PICK_ACCOUNT_JS, self.email) or "")
            except Exception:  # noqa: BLE001 - a page that will not answer is not a wall
                picked = ""
            if picked:
                page.wait_for_timeout(3500)
                return True

        # The address.
        for selector in _EMAIL_FIELDS:
            try:
                field = page.query_selector(selector)
            except Exception:  # noqa: BLE001
                field = None
            if field is None:
                continue
            try:
                field.fill(self.email)
                field.press("Enter")
                page.wait_for_timeout(3500)
                return True
            except Exception:  # noqa: BLE001
                return False

        # Nothing to fill in: a step that only has a button on it.
        try:
            pressed = str(page.evaluate(_PRESS_NEXT_JS) or "")
        except Exception:  # noqa: BLE001
            pressed = ""
        if pressed:
            page.wait_for_timeout(3500)
            return True
        return False

    def _sign_in_reason(self) -> str:
        """Why the sign-in could not be finished, in Google's own words.

        Three things stop it, and the student has to do a different
        thing about each one:

        * a password Google refuses -- the password has to be typed by
          hand, and it may well have been changed;
        * a captcha -- only a person can answer that;
        * a verification that only the student can give.

        Saying "the sign-in could not be completed" sends a student to
        change a password that was perfectly fine.
        """

        try:
            text = str(
                self.page.evaluate("() => (document.body ? document.body.innerText : '') || ''")
            ).lower()
        except Exception:  # noqa: BLE001 - a page that will not answer is not a reason
            return ""
        if "wrong password" in text or "couldn't sign you in" in text:
            return "wrong-password"
        if "unusual traffic" in text or "captcha" in text or "recaptcha" in text:
            return "captcha"
        if "verify it's you" in text or "verification code" in text:
            return "verify"
        return ""

    def _sign_in_message(self) -> str:
        """What to tell the student when Google wants a sign-in.

        The one thing the student can do comes **first**.  A note that
        explains the problem and leaves the action for the student to
        find is a note that leaves the problem in place.
        """

        reason = self._sign_in_reason()
        if reason == "wrong-password":
            return (
                "Press 'Sign in again' on the Google card: Google refused "
                "the password the assistant kept, so the session cannot be "
                "made by itself. Type your Google password in the window "
                "that opens."
            )
        if reason == "captcha":
            return (
                "Press 'Sign in again' on the Google card: Google is asking "
                "for a captcha, and a captcha needs a person. Answer Google "
                "in the window that opens."
            )
        if reason == "verify":
            return (
                "Press 'Sign in again' on the Google card: Google is asking "
                "to verify that it is you, and only you can answer that. "
                "Answer Google in the window that opens."
            )
        if self.password:
            return (
                "Press 'Sign in again' on the Google card: Google asked for "
                "the password again and the sign-in could not be completed. "
                "The assistant will sign in with the password it kept."
            )
        return (
            "Press 'Sign in again' on the Google card: Google is asking for "
            "your Google password again, so the session has to be made "
            "afresh. Type your Google password in the window that opens -- "
            "after that the assistant keeps the session itself."
        )


# ----------------------------------------------------------------------
# The Classroom
# ----------------------------------------------------------------------

_COURSES_JS = r"""() => {
    var cards = document.querySelectorAll('li[data-course-id]');
    var out = [];
    for (var i = 0; i < cards.length; i++) {
        var card = cards[i];
        var id = card.getAttribute('data-course-id') || '';
        if (!id) continue;

        var headingNode = card.querySelector('h1, h2, h3, [role="heading"]');
        var heading = headingNode
            ? (headingNode.innerText || '').replace(/\s+/g, ' ').trim()
            : '';
        if (!heading) continue;

        // Every short piece of text in the card, in the order the card
        // holds them.
        var parts = [];
        var nodes = card.querySelectorAll('*');
        for (var j = 0; j < nodes.length; j++) {
            var text = (nodes[j].innerText || '').replace(/\s+/g, ' ').trim();
            if (!text || text.length > 80) continue;
            parts.push(text);
        }

        // The heading is the name and the section together.  The name
        // is the longest piece of the card that begins the heading and
        // leaves a short remainder, which is the section.
        var name = '';
        for (var k = 0; k < parts.length; k++) {
            var part = parts[k];
            if (part === heading) continue;
            if (heading.indexOf(part) !== 0) continue;
            var rest = heading.substring(part.length).trim();
            if (rest.length > 24) continue;
            if (part.length > name.length) name = part;
        }
        if (!name) name = heading;
        var section = heading.substring(name.length).trim();

        // The teacher is the piece that comes after the section: the
        // card holds the heading, then the name, then the section, and
        // then the teacher.  The card's own text is not the teacher
        // either, and neither is the sentence Google puts in every
        // card about the work that is due.
        var teacher = '';
        var sectionAt = -1;
        for (var s = 0; s < parts.length; s++) {
            if (parts[s] === section) { sectionAt = s; }
        }
        for (var m = sectionAt + 1; m < parts.length; m++) {
            var candidate = parts[m];
            if (!candidate) continue;
            if (candidate.length > 60) continue;
            if (candidate.indexOf(heading) === 0) continue;
            var lowered = candidate.toLowerCase();
            var noise = false;
            for (var n = 0; n < __NOISE__.length; n++) {
                if (lowered.indexOf(__NOISE__[n]) >= 0) { noise = true; break; }
            }
            if (noise) continue;
            teacher = candidate;
            break;
        }

        out.push({id: id, name: name, section: section, teacher: teacher});
    }
    return out;
}"""

#: The placeholder the noise list is put into.  It is a name of its
#: own so that the substitution cannot land in the middle of another
#: word: the first version of this used ``NOISE``, and the substitution
#: turned ``NOISE.length`` into the length of a *comma expression* --
#: which in JavaScript is the last item of the list, not the list.  The
#: teacher of every course came back empty, and nothing said why.
_COURSES_JS = _COURSES_JS.replace("__NOISE__", json.dumps(list(_CARD_NOISE)))

_WORK_JS = r"""() => {
    var out = [];
    var nodes = document.querySelectorAll('li[data-stream-item-id]');
    for (var i = 0; i < nodes.length; i++) {
        var node = nodes[i];
        // The item holds three blocks: the kind of it with its icon,
        // the name of it with its date, and the options button.
        var root = node.querySelector('[jsname="tdoU3e"]') || node;
        var blocks = [];
        for (var k = 0; k < root.children.length; k++) {
            var text = (root.children[k].innerText || '').replace(/\s+/g, ' ').trim();
            if (text) blocks.push(text);
        }
        var pieces = [];
        var inner = node.querySelectorAll('*');
        for (var j = 0; j < inner.length; j++) {
            var piece = (inner[j].innerText || '').replace(/\s+/g, ' ').trim();
            if (!piece || piece.length > 120) continue;
            pieces.push(piece);
        }
        // The chip beside the work is where Classroom says what the
        // student has done with it: "Completed Assignment" for work
        // that was handed in, "Assignment" for work that was not.
        // The row's own text holds the chip as well, but it also
        // holds the title and the date, and those are read for other
        // things.
        var chip = '';
        var chipNode = node.querySelector('.PazDv');
        if (chipNode) {
            chip = (chipNode.innerText || '').replace(/\s+/g, ' ').trim();
        }
        if (!chip) {
            // The class name Google gives the chip may change, so the
            // chip is found by what it says as well: a short text that
            // is a state on its own, or a state followed by the kind
            // of the work.
            var phrases = __STATES__;
            var kinds = __KINDS__;
            var shorts = node.querySelectorAll('div, span, a');
            for (var c = 0; c < shorts.length && !chip; c++) {
                var piece = (shorts[c].innerText || '')
                    .replace(/\s+/g, ' ').trim();
                if (!piece || piece.length > 40) continue;
                var low = piece.toLowerCase();
                var ok = false;
                for (var p = 0; p < phrases.length && !ok; p++) {
                    if (low === phrases[p]) { ok = true; break; }
                    for (var k = 0; k < kinds.length; k++) {
                        if (low === phrases[p] + ' ' + kinds[k]) {
                            ok = true;
                            break;
                        }
                    }
                }
                if (ok) chip = piece;
            }
        }
        out.push({
            id: node.getAttribute('data-stream-item-id') || '',
            kind: node.getAttribute('data-stream-item-type') || '',
            chip: chip,
            text: (node.innerText || '').replace(/\s+/g, ' ').trim(),
            blocks: blocks,
            pieces: pieces
        });
    }
    return out;
}"""

#: The states and the kinds are put into the page's own script, so that
#: the chip can be found by what it says and not only by the class name
#: Google happens to give it today.
_WORK_JS = _WORK_JS.replace("__STATES__", json.dumps(list(_WORK_STATES)))
_WORK_JS = _WORK_JS.replace("__KINDS__", json.dumps(list(_WORK_KINDS)))


def _course_entries(browser: _Browser) -> list[dict[str, Any]]:
    """The student's classrooms, as the cards hold them."""

    browser.open(CLASSROOM_HOME, wait_for=COURSE_CARD)
    courses = browser.page.evaluate(_COURSES_JS) or []
    entries: list[dict[str, Any]] = []
    for course in courses:
        entries.append(
            {
                "id": str(course.get("id", "")),
                "name": str(course.get("name", "")),
                "section": str(course.get("section", "")),
                "teacher": str(course.get("teacher", "")),
                "assignments": [],
                "error": "",
            }
        )
    return entries


def _work_entries(browser: _Browser, course_id: str) -> list[dict[str, Any]]:
    """The coursework of one course."""

    browser.open(CLASSROOM_WORK.format(course=_encoded(course_id)), wait_for=WORK_ITEM)
    items = browser.page.evaluate(_WORK_JS) or []
    assignments: list[dict[str, Any]] = []
    for item in items:
        assignment = _assignment(item)
        if assignment:
            assignments.append(assignment)
    return assignments


_STREAM_JS = r"""() => {
    var out = [];
    var nodes = document.querySelectorAll('div[data-stream-item-id]');
    for (var i = 0; i < nodes.length; i++) {
        var node = nodes[i];
        var text = (node.innerText || '').replace(/\s+/g, ' ').trim();
        if (!text) continue;
        // The heading of the post: "Post by <who>" for an announcement,
        // 'Material: "The name of it"' for a thing that was posted.  A
        // node without one is the page's own furniture -- the options
        // button, the empty box -- and not a post at all.
        var head = node.querySelector('h2');
        var heading = head ? (head.innerText || '').replace(/\s+/g, ' ').trim() : '';
        if (!heading) continue;
        // The comment box is part of the page and not of the post.
        if (heading.indexOf('No class comments') >= 0) continue;
        // The body of the post: the longest piece of it that is neither
        // the header nor the noise of the buttons around it.  The header
        // holds the options button, and the button's own name is in the
        // text -- so a piece that holds it is not the body.
        //
        // The lines are kept.  A syllabus is written in lines, and a
        // syllabus written in one line is harder to read and harder to
        // quote.
        var body = '';
        var bodyEl = null;
        var all = node.querySelectorAll('*');
        for (var j = 0; j < all.length; j++) {
            var el = all[j];
            var piece = (el.innerText || '').replace(/[ \t]+/g, ' ').trim();
            if (!piece) continue;
            if (piece.indexOf('more_vert') >= 0) continue;
            if (piece.indexOf('Add comment') >= 0) continue;
            if (piece.length > body.length) {
                body = piece;
                bodyEl = el;
            } else if (piece.length === body.length && bodyEl && bodyEl.contains(el)) {
                // The same words, further in.  The inner one is the
                // message itself.
                body = piece;
                bodyEl = el;
            }
        }
        // The day of it: the shortest piece that begins with "Created".
        // The longer ones repeat it.
        var when = '';
        for (var k = 0; k < all.length; k++) {
            var piece2 = (all[k].innerText || '').replace(/\s+/g, ' ').trim();
            if (piece2.indexOf('Created ') !== 0) continue;
            if (piece2.length > 40) continue;
            var stamp = piece2.replace(/^Created\s+/, '').trim();
            if (!stamp) continue;
            if (when && stamp.length >= when.length) continue;
            when = stamp;
        }
        var bold = node.querySelector('b');
        out.push({
            text: text,
            body: body,
            heading: heading,
            when: when,
            title: bold ? (bold.innerText || '').replace(/\s+/g, ' ').trim() : '',
            kind: node.getAttribute('data-stream-item-type') || ''
        });
    }
    return out;
}"""

#: The heading of an announcement: "Post by Sheikh Hasanul Banna".
_POST_AUTHOR = re.compile(r"^Post by (.+?)\s*(?:Created|$)")
#: The heading of a posted thing: 'Material: "Lecture Slide 4"'.
_POST_HEADING = re.compile(r'^(Material|Assignment|Question|Announcement|Topic):\s*"(.*?)"\s*$')
#: 'Material: "Lecture Slide 4" Sheikh Hasanul Banna posted a new
#: material' -- the name of the thing, who posted it and what kind of
#: thing it is.
_POST_POSTED = re.compile(r'"([^"]*?)"\s+([^"]*?)\s+posted a new (\w+)')
#: The same, for a post whose name is not in quotes.
_POST_POSTED_LOOSE = re.compile(r"(.+?)\s+posted a new (\w+)")
#: The boilerplate in front of what a posted thing says.
_POST_BOILERPLATE = re.compile(r"^.*?\bposted a new \w+:?\s*", re.S)
#: "Created Oct 8" -- the day of it, at the front of what is left.
_POST_CREATED = re.compile(r"^Created\s+.{0,40}")
#: "Created Oct 8" -- the day of it.
_POST_DATE = re.compile(r"Created (\w+ \d+(?:, \d+)?)")

#: The headings that are the page's own furniture and not a post.
_POST_NOISE = ("no class comments", "add comment", "more options")


def _post(item: dict[str, Any]) -> dict[str, Any] | None:
    """One post of the stream, as the student sees it.

    The post is read in three pieces: the heading, which says what kind
    of a post it is and who made it; the title, which is the name of
    the thing; and the body, which is what it says.

    The page's furniture is not a post.  Every post is followed by its
    own options button and its own comment box, and a reader that took
    those for posts would tell the student that the teacher posted
    "More options" -- which is true of every course and useless in
    every answer.

    What a posted thing says is what is left of it once Google's own
    words are taken off: 'Material: "Lecture Slide 4" Sheikh Hasanul
    Banna posted a new material: Lecture Slide 4 Created Nov 20' says
    nothing of itself, and the name of the thing and the day of it are
    already known.  An announcement has no such words in front of it,
    and its body is its message.
    """

    text = str(item.get("text") or "").strip()
    body = str(item.get("body") or "").strip()
    heading = str(item.get("heading") or "").strip()
    title = str(item.get("title") or "").strip()
    when = str(item.get("when") or "").strip()
    if not heading or not text:
        return None
    lowered = heading.lower()
    if any(noise in lowered for noise in _POST_NOISE):
        return None

    kind = ""
    author = ""
    match = _POST_AUTHOR.match(heading)
    if match:
        # An announcement: the teacher wrote something to the class.
        author = match.group(1).strip()
        kind = "announcement"
    else:
        match = _POST_HEADING.match(heading)
        if match:
            kind = match.group(1).strip().lower()
            title = title or match.group(2).strip()

    # What the post says, with Google's words taken off the front.
    said = body
    match = _POST_POSTED.search(said)
    if match:
        author = author or match.group(2).strip()
        kind = kind or match.group(3).strip().lower()
        said = _POST_BOILERPLATE.sub("", said, count=1).strip()
    else:
        match = _POST_POSTED_LOOSE.match(said)
        if match:
            author = author or match.group(1).strip()
            kind = kind or match.group(2).strip().lower()
            said = _POST_BOILERPLATE.sub("", said, count=1).strip()
    # The name of the thing is already the title, and the day of it is
    # already the date; neither has to be said twice.
    if title and said.startswith(title):
        said = said[len(title):].strip()
    said = _POST_CREATED.sub("", said, count=1).strip()
    if not title:
        # An announcement with no title of its own: the first line of
        # what it says is its name.
        first = said.split("\n", 1)[0].strip()
        if first and len(first) <= 120:
            title = first
    return {
        "title": title,
        "author": author,
        "date": when,
        "text": said,
        "kind": kind,
    }


def _stream_entries(browser: _Browser, course_id: str) -> list[dict[str, Any]]:
    """What the teacher posted in one course, newest first.

    The stream holds the announcements, the materials and the questions:
    a course's exam syllabus and its suggested topics live here, and
    nowhere else.  It is read for the same reason the coursework is read
    -- the student asks a question about their course and the answer is
    in their classroom.
    """

    browser.open(CLASSROOM_STREAM.format(course=_encoded(course_id)), wait_for=STREAM_ITEM)
    items = browser.page.evaluate(_STREAM_JS) or []
    posts: list[dict[str, Any]] = []
    for item in items:
        post = _post(item)
        if post:
            posts.append(post)
    return posts


def _assignment(item: dict[str, Any]) -> dict[str, Any] | None:
    """One piece of coursework, as the list holds it.

    The item holds three blocks: the kind of it with its icon, the
    name of it with its date, and the options button.  The name and
    the date are in one block, and the date says which of them it is.
    """

    blocks = [str(block) for block in (item.get("blocks") or [])]
    text = str(item.get("text", ""))
    pieces = [str(piece) for piece in (item.get("pieces") or [])]

    body = ""
    # The item holds three blocks: the kind of it with its icon, the
    # name of it with its date, and the options button.  The second
    # one is the one that says what the piece of coursework is.
    for block in blocks[1:]:
        if "more_vert" in block or block.lower() == "more options":
            continue
        body = block
        break
    if not body:
        body = text

    title = ""
    due = ""
    for marker in (" Due ", " Posted ", " Edited ", " due ", " posted ", " edited "):
        if marker in body:
            head, _, tail = body.partition(marker)
            title = head.strip()
            if marker.strip().lower() == "due":
                due = tail.strip()
            break
    else:
        title = body.strip()
    if not title:
        title = _title_from_pieces(pieces)
    if not title:
        return None

    state = _work_state(str(item.get("chip", "")), text, pieces)
    return {
        "title": title.strip('"').strip()[:160],
        "type": str(item.get("kind", "")),
        "due": due or _work_due(text, pieces),
        "state": state,
        "link": "",
        "description": "",
        "assigned": None,
        "max_points": None,
        "submission_state": state,
    }


def _title_from_pieces(pieces: list[str]) -> str:
    """The name of a piece of coursework, taken from the pieces of it.

    The name is the first piece that is not the kind of it, not the
    icon, not a date, and does not hold another piece inside it.
    """

    for index, piece in enumerate(pieces):
        if not piece or piece.lower() in _WORK_ICONS:
            continue
        if piece.lower() in ("material", "assignment", "question", "announcement"):
            continue
        if piece.lower().startswith(("posted", "due")):
            continue
        if "more_vert" in piece or piece.lower() == "more options":
            continue
        if any(later and later in piece for later in pieces[index + 1 :]):
            continue
        return piece.strip('"').strip()
    return ""


_DUE_TEXT = re.compile(
    r"due\s+([A-Z][a-z]{2,8}\s+\d{1,2}(?:,\s*\d{1,2}:\d{2}\s*[AP]M)?"
    r"|\d{1,2}\s+[A-Z][a-z]{2,8}(?:,?\s*\d{4})?)",
    re.IGNORECASE,
)


def _work_due(text: str, pieces: list[str]) -> str:
    """When it is due."""

    match = _DUE_TEXT.search(text)
    if match:
        return match.group(1).strip()
    for piece in pieces:
        found = _DUE_TEXT.search(piece)
        if found:
            return found.group(1).strip()
    return ""


def _state_in(text: str) -> str:
    """The state word in this text, when there is one.

    A phrase is looked for as it is written, and a single word has to
    be a whole word: "template" holds "late" inside it, and a piece
    of work is not late because its title mentions a template.
    """

    lowered = (text or "").lower()
    for word in _WORK_STATES:
        if " " in word:
            if word in lowered:
                return word
            continue
        if re.search(rf"\b{re.escape(word)}\b", lowered):
            return word
    return ""


def _work_state(chip: str, text: str, pieces: list[str]) -> str:
    """What the student has done with it.

    The chip beside the work is where Classroom says it, so it is read
    first: it reads "Completed Assignment" for work the student has
    handed in, and "Assignment" for work they have not.  The rest of
    the row is read afterwards, because the older Classroom wrote the
    state in the row's own words.
    """

    for source in (chip, text) + tuple(pieces):
        state = _state_in(source)
        if state:
            return state
    return ""


def classroom_snapshot(
    session: Any, *, password: str = "", only: str = ""
) -> dict[str, Any]:
    """Everything about the student's classroom, read in one browser.

    The shape is the one the OAuth reader produces, so that everything
    downstream works the same way whichever way the student connected.

    ``password`` is the student's own Google password, when the account
    store keeps it: Google asks for it again when the session has gone
    old, and the reading answers the question rather than giving up.

    ``only`` is a course of the student's: the name of one, or the code
    of one.  When it is given, only that course is read -- its
    coursework and its posts -- and the other courses are left out.
    Every course is two pages of a browser, and a question about one
    course should not wait for the courses it says nothing about.
    """

    if not available():
        raise GoogleError("There is no browser on this machine to read Google with.")
    with _Browser(session, password) as browser:
        entries = _course_entries(browser)
        wanted = [entry for entry in entries if course_is(entry, only)] if only else entries
        for entry in wanted:
            try:
                entry["assignments"] = _work_entries(browser, entry["id"])
            except GoogleError as error:
                entry["error"] = str(error)[:160]
            try:
                entry["posts"] = _stream_entries(browser, entry["id"])
            except GoogleError as error:
                entry["posts_error"] = str(error)[:160]
        if only:
            # The courses that were not read are still part of the
            # student's classroom, and the answer has to say so rather
            # than pretend they do not exist.
            for entry in entries:
                if entry in wanted:
                    continue
                entry["skipped"] = "not read: the question named another course"
    return {"courses": entries, "_fetched_at": time.time()}


def course_is(entry: dict[str, Any], wanted: str) -> bool:
    """Is this the course the question named?

    The name of a course carries its code -- "263 CSE403.17 Internet and
    Web Technologies" -- and the question may name either.  So both are
    looked for, and a course is the wanted one when the name carries
    what was asked for.
    """

    needle = str(wanted or "").strip().lower()
    if not needle:
        return True
    name = str(entry.get("name") or "").lower()
    section = str(entry.get("section") or "").lower()
    if needle in name or needle in section:
        return True
    # "CSE437" for a course called "CSE437.19 Machine Learning".
    code = needle.split()[0] if needle.split() else needle
    return bool(code) and code in name


# ----------------------------------------------------------------------
# The Calendar
# ----------------------------------------------------------------------

_FEED_JS = r"""() => {
    var out = [];
    var nodes = document.querySelectorAll('input, textarea, [contenteditable]');
    for (var i = 0; i < nodes.length; i++) {
        var value = nodes[i].value || nodes[i].getAttribute('value') || '';
        if (value && value.indexOf('calendar/ical') >= 0) out.push(value);
        var text = nodes[i].innerText || '';
        if (text && text.indexOf('calendar/ical') >= 0) {
            var found = text.match(/https?:\/\/[^\s"']*calendar\/ical[^\s"']*/);
            if (found) out.push(found[0]);
        }
    }
    return out;
}"""

_EVENT_JS = r"""() => {
    var out = [];
    var nodes = document.querySelectorAll('[data-eventid], [jsname="VtG6u"], [jsname="EB9sGe"]');
    for (var i = 0; i < nodes.length; i++) {
        var node = nodes[i];
        var text = (node.innerText || '').replace(/\s+/g, ' ').trim();
        if (!text || text.length > 200) continue;
        out.push({
            id: node.getAttribute('data-eventid') || '',
            label: node.getAttribute('aria-label') || '',
            text: text
        });
        if (out.length > 60) break;
    }
    return out;
}"""


def _unfold(text: str) -> Iterator[str]:
    """The lines of a feed, with the folded ones put back together."""

    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    joined: list[str] = []
    for line in lines:
        if line[:1] in (" ", "\t") and joined:
            joined[-1] += line[1:]
        else:
            joined.append(line)
    return iter(joined)


def _unescape(value: str) -> str:
    return (
        value.replace("\\n", "\n")
        .replace("\\N", "\n")
        .replace("\\,", ",")
        .replace("\\;", ";")
        .replace("\\\\", "\\")
    )


def _events_from_feed(text: str, limit: int = 20) -> list[dict[str, Any]]:
    """The events in a calendar feed."""

    events: list[dict[str, Any]] = []
    current: dict[str, str] | None = None
    for line in _unfold(text):
        if line.strip() == "BEGIN:VEVENT":
            current = {}
            continue
        if line.strip() == "END:VEVENT":
            if current:
                events.append(_event(current))
            current = None
            continue
        if current is None or ":" not in line:
            continue
        name, _, value = line.partition(":")
        current[name.split(";")[0].strip().upper()] = _unescape(value.strip())
        if len(events) >= limit:
            break
    return events


def _event(fields: dict[str, str]) -> dict[str, Any]:
    """One event, in the shape the rest of the program expects."""

    return {
        "title": fields.get("SUMMARY") or "(no title)",
        "start": fields.get("DTSTART", ""),
        "location": fields.get("LOCATION", ""),
        "meet_link": _meet_from(fields),
        "link": fields.get("URL", ""),
    }


def _meet_from(fields: dict[str, str]) -> str:
    """The Meet link of an event, if it has one."""

    for key in ("X-GOOGLE-CONFERENCE", "ORGANIZER", "DESCRIPTION"):
        found = re.search(r"https://meet\.google\.com/[a-z0-9\-]+", fields.get(key, ""))
        if found:
            return found.group(0)
    return ""


def calendar_snapshot(
    session: Any, *, weeks: int = 4, wanted: int = 4, password: str = ""
) -> list[dict[str, Any]]:
    """The events on the student's calendar.

    The weeks are walked forward until there is something to say: the
    week that opens is often empty, and a reader that stopped there
    would tell a student that their calendar is empty when their class
    is on Tuesday of next week.

    The calendar's own private feed is used when one can be had, and
    the page is read when it cannot: a feed is text and a grid of
    coloured chips is not.
    """

    if not available():
        raise GoogleError("There is no browser on this machine to read Google with.")
    with _Browser(session, password) as browser:
        browser.open(CALENDAR_HOME)
        events = [_event_from_page(item) for item in browser.page.evaluate(_EVENT_JS) or []]
        for _ in range(max(0, weeks)):
            if len(events) >= wanted:
                break
            try:
                # The button is under an overlay that Google puts over
                # the calendar while it draws, so the click is forced.
                browser.page.get_by_label("Next week").first.click(timeout=8000, force=True)
            except Exception:  # noqa: BLE001 - a calendar that will not move is read as it is
                break
            browser.page.wait_for_timeout(5000)
            for item in browser.page.evaluate(_EVENT_JS) or []:
                events.append(_event_from_page(item))
        if events:
            return events

        # Nothing on the page: try the calendar's own feed.
        feed = ""
        try:
            browser.open(CALENDAR_SETTINGS, settle=7000)
            feeds = browser.page.evaluate(_FEED_JS) or []
            if feeds:
                feed = str(feeds[0])
        except GoogleError:
            feed = ""
        if not feed:
            return []
        answer = browser.context.request.get(
            feed, headers={"Accept": "text/calendar,*/*"}, timeout=30000
        )
        body = answer.text()
        return _events_from_feed(body) if "BEGIN:VEVENT" in body else []


_TIME_TEXT = re.compile(r"(\d{1,2}:\d{2}\s*[AP]M)", re.IGNORECASE)
_DATE_TEXT = re.compile(r"([A-Z][a-z]{2,8}\s+\d{1,2}(?:,\s*\d{4})?)")


def _event_from_page(item: dict[str, Any]) -> dict[str, Any]:
    """One event, as the page holds it.

    The chip names the event and then says when it is and whose
    calendar it is on: *Victory Day All day, Victory Day, Calendar:
    Holidays in Bangladesh, December 16, 2026*.
    """

    text = str(item.get("text", ""))
    label = str(item.get("label", ""))
    lines = [line.strip() for line in text.split("\n") if line.strip()]
    body = " ".join(lines) if lines else ""
    if not body:
        body = label

    title = body
    start = ""
    head, separator, _ = body.partition(" All day,")
    if separator:
        title = head.strip()
    else:
        timed = re.match(r"^(\d{1,2}[:.]\d{2}\s*[AP]M)\s*[–-]?\s*(.+)$", body, re.IGNORECASE)
        if timed:
            start = timed.group(1)
            title = timed.group(2).strip()
        else:
            title = body.split(",")[0].strip()

    if not start:
        found = _TIME_TEXT.search(body)
        if found:
            start = found.group(1)
        else:
            found = _DATE_TEXT.search(body)
            if found:
                start = found.group(1)
            elif "all day" in body.lower():
                start = "All day"

    return {
        "title": title or "(no title)",
        "start": start,
        "location": "",
        "meet_link": _meet_from({"DESCRIPTION": text, "X-GOOGLE-CONFERENCE": label}),
        "link": "",
    }
