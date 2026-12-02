"""The note must promise only what the bridge can do.

The note ended with "The bridge keeps trying, so this clears itself
when the network comes back."  That is not a thing the bridge can do
on its own: the registration failed, the saved session was cleared, and
WhatsApp wants a **new** device registration -- which means a code,
and the code has to be scanned by the student.  So the note promised
that the student could do nothing and the phone would be linked again,
and it could not be.

What is true: the bridge keeps trying, so it will reach WhatsApp again
when the network allows, and when it does it asks for a code again --
and that code is the student's to scan.

Run this once; it is atomic per file.
"""

from __future__ import annotations

import pathlib
import sys

TARGET = pathlib.Path(
    r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu"
    r"\campus_pu\integrations\whatsapp_link.py"
)

OLD = '''                "Nothing was changed on your phone and nothing was sent "
                "from it. The bridge keeps trying, so this clears itself "
                "when the network comes back."
'''

NEW = '''                "Nothing was changed on your phone and nothing was sent "
                "from it. The bridge keeps trying, so it will reach "
                "WhatsApp again when the network allows -- and when it "
                "does it asks for a code again, and that code is yours "
                "to scan."
'''


def main() -> int:
    raw = TARGET.read_bytes().decode("utf-8")
    if "and that code is yours" in raw:
        print("already done")
        return 0
    text = raw.replace("\r\n", "\n")
    if text.count(OLD) != 1:
        raise SystemExit("the file does not contain what was expected")
    text = text.replace(OLD, NEW, 1)
    # The file is LF, and it stays LF.
    TARGET.write_bytes(text.encode("utf-8"))
    print("the note promises only what it can do now")
    return 0


if __name__ == "__main__":
    sys.exit(main())
