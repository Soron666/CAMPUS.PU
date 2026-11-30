"""A notification about a link opens the link.

"A class meeting has been posted" is only useful if the student can get
to it, so the desktop notification carries the address and opens it
when it is clicked.  The chat message was already a real link: the
markdown renderer turns ``[Join the meeting](https://meet.google.com/…)``
into an anchor.
"""

from __future__ import annotations

import pathlib

APP = pathlib.Path(__file__).resolve().parent.parent / "campus_pu" / "api" / "web" / "app.js"

MARKER = "var url = notice.url || \"\";"

OLD = """  function desktopNotice(notice) {
    if (!("Notification" in window) || Notification.permission !== "granted") return;
    try {
      var note = new Notification("CAMPUS.PU \u2014 " + notice.title, {
        body: notice.text,
        tag: notice.title
      });
      note.onclick = function () { window.focus(); };
    } catch (e) { /* the browser said no, and that is allowed */ }
  }"""

NEW = """  function desktopNotice(notice) {
    if (!("Notification" in window) || Notification.permission !== "granted") return;
    try {
      var note = new Notification("CAMPUS.PU \u2014 " + notice.title, {
        body: notice.text,
        tag: notice.title
      });
      // A notification that is about a link opens the link.  "A class
      // meeting has been posted" is only useful if the student can get
      // to it, and a notification that only says there is one is a
      // notification the student has to go and look for.
      var url = notice.url || "";
      note.onclick = function () {
        window.focus();
        if (url) window.open(url, "_blank", "noopener");
      };
    } catch (e) { /* the browser said no, and that is allowed */ }
  }"""


def main() -> int:
    raw = APP.read_bytes().decode("utf-8")
    text = raw.replace("\r\n", "\n")
    if MARKER in text:
        print("already done")
        return 0
    if OLD not in text:
        raise SystemExit("the notification could not be found: the file has changed")
    text = text.replace(OLD, NEW, 1)
    APP.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    print(f"{APP}: 1 change")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
