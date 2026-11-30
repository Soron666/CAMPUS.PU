"""Give the Google card a way to sign in again, without losing the card.

The Google session Google hands out is a session: Google checks it, and
every so often it asks for the password again.  The password is kept
encrypted beside the session, so the sign-in can be done by the
machine -- but the student still needs a button to press.

This splices ``app.js``:

  * ``connectorCard`` takes one more argument -- a second button for a
    card that is already connected;
  * the Google card passes one: "Sign in again".

The file is CRLF and stays CRLF: the splice works on the text with the
line endings taken out and puts them back afterwards.
"""

from __future__ import annotations

import pathlib

APP = pathlib.Path(__file__).resolve().parent.parent / "campus_pu" / "api" / "web" / "app.js"

MARKER = "Sign in again"

SIGNATURE_OLD = (
    "  function connectorCard(name, title, description, formFields, onSubmit, connected, note) {"
)
SIGNATURE_NEW = (
    "  function connectorCard(name, title, description, formFields, onSubmit, connected, note,"
    " extraButton) {"
)

CONNECTED_OLD = """    if (connected) {
      var connected2 = elFrom("div", "connector-connected");
      connected2.appendChild(elFrom("span", null, connected.hint || "Connected"));
      var remove = elFrom("button", "mini-btn", "Disconnect");"""
CONNECTED_NEW = """    if (connected) {
      var connected2 = elFrom("div", "connector-connected");
      var hint = elFrom("span", null, connected.hint || "Connected");
      connected2.appendChild(hint);
      if (extraButton) {
        // A second way out of the card, for a connector that can be
        // signed into again: the student presses one button and the
        // machine does the sign-in.
        var again = elFrom("button", "mini-btn", extraButton.label);
        again.type = "button";
        again.addEventListener("click", function () {
          extraButton.onClick(hint);
        });
        connected2.appendChild(again);
      }
      var remove = elFrom("button", "mini-btn", "Disconnect");"""

CARD_OLD = """      status.google && status.google.connected
        ? {
            hint: (status.google.account || "signed in with Google")
              + (status.google.signed_in ? " \u00b7 signed in" : " \u00b7 waiting for Google's sign-in")
          }
        : googleSigninNote(status.google)
    ));"""
CARD_NEW = """      status.google && status.google.connected
        ? {
            hint: (status.google.account || "signed in with Google")
              + (status.google.signed_in ? " \u00b7 signed in" : " \u00b7 waiting for Google's sign-in")
          }
        : googleSigninNote(status.google),
      {
        label: "Sign in again",
        onClick: function (hint) {
          hint.textContent = "Opening a browser window...";
          api("/me/connectors/google/reconnect", { method: "POST" })
            .then(function (data) {
              if (data && data.browser) {
                // A window has opened on the student's own screen; the
                // card watches it and says what it is doing.
                watchGoogleSignin();
                renderAccountPanel();
                return;
              }
              hint.textContent = "Signed in.";
            })
            .catch(function (error) {
              hint.textContent =
                (error && error.message) || "The sign-in could not be started.";
            });
        }
      }
    ));"""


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
        (SIGNATURE_OLD, SIGNATURE_NEW, "connectorCard signature"),
        (CONNECTED_OLD, CONNECTED_NEW, "connected branch"),
        (CARD_OLD, CARD_NEW, "google card"),
    ):
        text, done = patch(text, old, new, name)
        made += 1 if done else 0
    if MARKER not in text:
        raise SystemExit("the button was not put in")
    APP.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    print(f"{APP}: {made} change(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
