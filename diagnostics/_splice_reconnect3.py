"""The Google card, with its arguments in the right order.

The card is built by ``connectorCard(name, title, description,
formFields, onSubmit, connected, note, extraButton, connectedFields)``.
The button and the password box were written into the ``note`` slot and
the ``extraButton`` slot, so the card showed ``[object Object]`` and no
button at all.

This puts them where they belong, and it also gives the card the note
it was written for: what the sign-in in the browser window is doing.
"""

from __future__ import annotations

import pathlib

APP = pathlib.Path(__file__).resolve().parent.parent / "campus_pu" / "api" / "web" / "app.js"

MARKER = "googleSigninNote(status.google) || null"

CALL_OLD = """      status.google && status.google.connected
        ? {
            hint: (status.google.account || "signed in with Google")
              + (status.google.signed_in ? " \u00b7 signed in" : " \u00b7 waiting for Google's sign-in")
          }
        : googleSigninNote(status.google),
      {
        label: "Sign in again","""
CALL_NEW = """      status.google && status.google.connected
        ? {
            hint: (status.google.account || "signed in with Google")
              + (status.google.signed_in ? " \u00b7 signed in" : " \u00b7 waiting for Google's sign-in")
          }
        : null,
      googleSigninNote(status.google) || null,
      {
        label: "Sign in again","""

COMMENT_OLD = """    // There is no client id to make and no client secret to copy out of
    // a console: the session that comes back is what is kept, and the
    // password is not.  A student who has never opened the Google Cloud
    // console can still see their own classroom."""
COMMENT_NEW = """    // There is no client id to make and no client secret to copy out of
    // a console: the session that comes back is what is kept, and the
    // password is kept beside it, encrypted.  A student who has never
    // opened the Google Cloud console can still see their own
    // classroom."""


def patch(text: str, old: str, new: str, name: str) -> tuple[str, bool]:
    """Make one change, once."""

    if new.strip() in text:
        return text, False
    if old not in text:
        raise SystemExit(f"the {name} could not be found: the file has changed")
    return text.replace(old, new, 1), True


def main() -> int:
    raw = APP.read_bytes().decode("utf-8")
    text = raw.replace("\r\n", "\n")
    made = 0
    for old, new, name in (
        (CALL_OLD, CALL_NEW, "google card arguments"),
        (COMMENT_OLD, COMMENT_NEW, "the comment above the card"),
    ):
        text, done = patch(text, old, new, name)
        made += 1 if done else 0
    if MARKER not in text:
        raise SystemExit("the note was not put in the right slot")
    APP.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    print(f"{APP}: {made} change(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
