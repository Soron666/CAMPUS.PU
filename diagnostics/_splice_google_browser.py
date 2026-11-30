"""The Google card, when Google wants a captcha.

A captcha cannot be solved by a program, so the card does not pretend
otherwise: the service opens a **browser window** on the student's own
screen, Google's own form asks for the password there, and the student
answers whatever Google asks for next.

The card then has two jobs:

* say what the window is doing -- "opening a browser", "typing the
  password", "waiting for Google to let the student in" -- so that a
  student who has been told "a window has opened" is not left guessing;
* watch for the result, and say "connected" or say why not.

It polls the connector list, not the sign-in itself: the sign-in
happens in the window, and the service keeps what came out of it.
"""

from __future__ import annotations

from pathlib import Path

JS = Path(__file__).resolve().parent.parent / "campus_pu" / "api" / "web" / "app.js"

SUBMIT_OLD = """        return api("/me/connectors/google", { method: "PUT", body: body })
          .then(function () {
            message.textContent =
              "Connected. Your classroom and your calendar are yours now.";
            var box = document.getElementById("googlePassword");
            if (box) box.value = "";
            loadAccount();
            renderAccountPanel();
          });"""

SUBMIT_NEW = """        return api("/me/connectors/google", { method: "PUT", body: body })
          .then(function (data) {
            var box = document.getElementById("googlePassword");
            if (box) box.value = "";
            if (data && data.browser) {
              // Google wants a captcha and a captcha needs a person.
              // A window has opened on the student's own screen; the
              // card watches it and says what it is doing.
              message.textContent = data.detail || "A browser window has opened.";
              watchGoogleSignIn();
              return;
            }
            message.textContent =
              "Connected. Your classroom and your calendar are yours now.";
            loadAccount();
            renderAccountPanel();
          });"""

NOTE_MARKER = """      status.google && status.google.connected"""

NOTE_NEW = """      status.google && status.google.connected
        ? {
            hint: (status.google.account || "signed in with Google")
              + (status.google.signed_in ? " · signed in" : " · waiting for Google's sign-in")
          }
        : googleSigninNote(status.google)
    ));"""

WATCHER = """
  // The sign-in that happens in a browser window.
  //
  // Google may ask the student for a captcha or a verification code,
  // and only a person can answer that.  So the card watches the
  // connector list and says what the window is doing, and stops
  // watching when the sign-in is over -- one way or the other.
  var googleSigninTimer = null;

  function watchGoogleSignIn() {
    if (googleSigninTimer) clearInterval(googleSigninTimer);
    googleSigninTimer = setInterval(function () {
      api("/me/connectors")
        .then(function (data) {
          var google = (data.connectors || {}).google || {};
          var signin = google.signin || {};
          if (signin.status === "running") return;
          if (googleSigninTimer) {
            clearInterval(googleSigninTimer);
            googleSigninTimer = null;
          }
          loadAccount().then(function () {
            renderAccountPanel();
          });
        })
        .catch(function () { /* the service is not answering; try again */ });
    }, 2500);
  }

  // What the card says about a sign-in that is going on, or that failed.
  function googleSigninNote(google) {
    var signin = (google && google.signin) || {};
    if (signin.status === "running") {
      return "A browser window is open" + (signin.step ? ": " + signin.step : "") +
        ". Finish the sign-in in that window.";
    }
    if (signin.status === "failed") {
      return signin.detail || "The sign-in in the browser did not finish.";
    }
    return "";
  }
"""


def read(path: Path) -> tuple[str, bool]:
    raw = path.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig" if bom else "utf-8")
    return text.replace("\r\n", "\n"), bom


def write(path: Path, text: str, bom: bool) -> None:
    out = text.replace("\n", "\r\n").encode("utf-8")
    if bom:
        out = b"\xef\xbb\xbf" + out
    path.write_bytes(out)


def main() -> None:
    js, bom = read(JS)

    if "watchGoogleSignIn" not in js:
        if SUBMIT_OLD not in js:
            raise SystemExit("could not find the Google card")
        js = js.replace(SUBMIT_OLD, SUBMIT_NEW, 1)
        # The note under the Google card: the block that starts with
        # the marker and ends with the closing of the card.
        start = js.index(NOTE_MARKER)
        end = js.index("    ));", start) + len("    ));")
        js = js[:start] + NOTE_NEW + js[end:]
        anchor = """  function connectorCard(name, title, description, formFields, onSubmit, connected, note) {"""
        if anchor not in js:
            raise SystemExit("could not find the connector card")
        js = js.replace(anchor, WATCHER.strip("\n") + "\n\n" + anchor, 1)
        write(JS, js, bom)
        print("the Google card watches the browser sign-in")
    else:
        print("already there")


if __name__ == "__main__":
    main()
