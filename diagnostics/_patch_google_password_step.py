"""Answer the password page, and say what went wrong when it fails.

The reader had the order of Google's sign-in backwards.  It looked for
the **account** first, and only then for the password:

* on the account chooser that is right -- the account tile is picked and
  Google moves on to the password page;
* on the password page it is wrong -- there is nothing to pick there,
  but the address is still on the screen in a corner, so the reader
  found "something with the address on it", clicked it, and went back
  to the beginning of the step.

So the sign-in stood on the password for ever, four times over, and the
student was told to press "Sign in again" when the password had been
sitting in the account store all along.

The password is therefore answered **first**: a page with a password box
on it is a page that wants the password, and nothing else on it is an
answer to that.

And when the sign-in still cannot be finished, the student is told
**which** of the three things stopped it -- a refused password, a
captcha, or a verification only they can give -- because "the sign-in
could not be completed" sends a student to change a password that was
fine.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")
PAGES = ROOT / "campus_pu" / "integrations" / "google_pages.py"

EDITS: list[tuple[str, str]] = [
    # The password is answered before the account.
    (
        '''    def _answer_one_step(self) -> bool:
        """Answer one step of Google's sign-in: the account, or the password."""

        page = self.page

        # Which account: the account is known, so it is picked.
        if self.email:
            try:
                picked = str(page.evaluate(_PICK_ACCOUNT_JS, self.email) or "")
            except Exception:  # noqa: BLE001 - a page that will not answer is not a wall
                picked = ""
            if picked:
                page.wait_for_timeout(3500)
                return True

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
            try:
                password_field.press("Enter")
                page.wait_for_timeout(3500)
                return True
            except Exception:  # noqa: BLE001
                return False
''',
        '''    def _answer_one_step(self) -> bool:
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
                # is being asked for.
                if not password_field.is_visible():
                    password_field = None
            except Exception:  # noqa: BLE001
                password_field = None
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
''',
    ),
    # More steps: a sign-in can ask more than one thing.
    (
        """        if not self.password:
            return False
        for _ in range(4):
            if not self._at_a_sign_in():
                return True
            if not self._answer_one_step():
                return False
        return not self._at_a_sign_in()""",
        """        if not self.password:
            return False
        for _ in range(6):
            if not self._at_a_sign_in():
                return True
            if not self._answer_one_step():
                return False
        return not self._at_a_sign_in()""",
    ),
    # And the student is told which of the three things stopped it.
    (
        '''    def _sign_in_message(self) -> str:
        """What to tell the student when Google wants a sign-in.

        The one thing the student can do comes **first**.  A note that
        explains the problem and leaves the action for the student to
        find is a note that leaves the problem in place.
        """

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
        )''',
        '''    def _sign_in_reason(self) -> str:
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
        )''',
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
    ok = patch(PAGES, EDITS, "def _sign_in_reason")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
