"""A button that is shown has to be pressable.

The student pressed "Show the code" once and the button never came
back: it was turned off when the request went out and it was only
turned on again when the request *failed*.  So after one successful
press the button was dead for the rest of the panel's life -- the card
looked broken rather than busy, and a student whose network had come
back could not ask for a code again without reloading the page.

The card draws itself again and again while it is waiting, and every
drawing turns the button on.

Run this once; it is atomic per file.
"""

from __future__ import annotations

import pathlib
import sys

TARGET = pathlib.Path(
    r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu"
    r"\campus_pu\api\web\app.js"
)

OLD = '''      show.hidden = false;
      unlink.hidden = true;
      // Keep asking while there is something to wait for: the bridge
'''

NEW = '''      show.hidden = false;
      // A button that is shown has to be pressable.  The button is
      // turned off while the request is in flight and it was never
      // turned on again: one press and "Show the code" was dead for the
      // rest of the panel's life.  A student whose network had come
      // back could not ask for a code again without reloading the page,
      // and a card with a dead button looks broken rather than busy.
      show.disabled = false;
      unlink.hidden = true;
      // Keep asking while there is something to wait for: the bridge
'''


def main() -> int:
    raw = TARGET.read_bytes().decode("utf-8")
    if "A button that is shown has to be pressable" in raw:
        print("already done")
        return 0
    text = raw.replace("\r\n", "\n")
    if text.count(OLD) != 1:
        raise SystemExit("the file does not contain what was expected")
    text = text.replace(OLD, NEW, 1)
    # The file is CRLF, and it stays CRLF.
    TARGET.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    print("the button is pressable again")
    return 0


if __name__ == "__main__":
    sys.exit(main())
