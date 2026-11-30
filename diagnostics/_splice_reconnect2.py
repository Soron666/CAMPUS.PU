"""The Google card: sign in again, with or without typing the password.

The first splice put the button on the card.  This one finishes the
job:

  * ``connectorCard`` can show fields on a card that is already
    connected, so the Google card can offer the password box beside
    the button;
  * the button uses the password in the box when there is one, and the
    password the assistant kept when there is not.

The file is CRLF and stays CRLF.
"""

from __future__ import annotations

import pathlib

APP = pathlib.Path(__file__).resolve().parent.parent / "campus_pu" / "api" / "web" / "app.js"

MARKER = "googlePasswordAgain"

SIGNATURE_OLD = (
    "  function connectorCard(name, title, description, formFields, onSubmit, connected, note,"
    " extraButton) {"
)
SIGNATURE_NEW = (
    "  function connectorCard(name, title, description, formFields, onSubmit, connected, note,"
    " extraButton, connectedFields) {"
)

CONNECTED_OLD = """    if (connected) {
      var connected2 = elFrom("div", "connector-connected");"""
CONNECTED_NEW = """    if (connected) {
      if (connectedFields) {
        // A connector that can be signed into again shows the field it
        // needs, so the student can hand the password over without
        // taking the connection apart first.
        connectedFields.forEach(function (item) {
          card.appendChild(item.label);
          card.appendChild(item.input);
        });
      }
      var connected2 = elFrom("div", "connector-connected");"""

CARD_OLD = """      {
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
CARD_NEW = """      {
        label: "Sign in again",
        onClick: function (hint) {
          // The password in the box wins.  Without one, the password
          // the assistant kept is used, and the student does not have
          // to remember it.
          var box = document.getElementById("googlePasswordAgain");
          var password = box ? box.value.trim() : "";
          var address = (status.google && status.google.account) || "";
          hint.textContent = "Opening a browser window...";
          var call = password
            ? api("/me/connectors/google", {
                method: "PUT",
                body: { account: address, secret: password }
              })
            : api("/me/connectors/google/reconnect", { method: "POST" });
          call.then(function (data) {
              if (box) box.value = "";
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
      },
      status.google && status.google.connected
        ? [field("Google password", "googlePasswordAgain", "password",
            "your Google password -- leave it empty if the assistant still has it")]
        : null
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
        raise SystemExit("the password box was not put in")
    APP.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    print(f"{APP}: {made} change(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
