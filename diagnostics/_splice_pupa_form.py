"""The reminder form has to say what the service said.

The page's own helper throws an ``Error`` whose **message** is the
service's ``detail`` -- that is how every other panel in the page
reports a refusal.  The new form was reading ``error.detail``, which an
``Error`` does not have, so a refused reminder -- a line with no time in
it -- said "the reminder could not be set" and threw away the reason the
service gave.

The reason is the whole point: "tell me when" is a better answer than
"something went wrong".
"""

from __future__ import annotations

from pathlib import Path

JS = Path(__file__).resolve().parent.parent / "campus_pu" / "api" / "web" / "app.js"

OLD = """        .catch(function (error) {
          message.textContent = (error && error.detail) || "The reminder could not be set.";
          set.disabled = false;
        });"""

NEW = """        .catch(function (error) {
          // The service's own words are the best answer here: "tell me
          // when" is better than "something went wrong".
          message.textContent =
            (error && error.message) || "The reminder could not be set.";
          set.disabled = false;
        });"""


def main() -> None:
    raw = JS.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig" if bom else "utf-8").replace("\r\n", "\n")
    if NEW in text:
        print("already there")
        return
    if OLD not in text:
        raise SystemExit("could not find the reminder form")
    text = text.replace(OLD, NEW, 1)
    out = text.replace("\n", "\r\n").encode("utf-8")
    if bom:
        out = b"\xef\xbb\xbf" + out
    JS.write_bytes(out)
    print("the form now says what the service said")


if __name__ == "__main__":
    main()
