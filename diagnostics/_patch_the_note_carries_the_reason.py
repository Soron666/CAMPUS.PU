"""Let the note carry the bridge's own words, whatever the state is.

The bridge keeps trying now, so the state it reports while it is trying
is "reconnecting" and not "error" -- and the note that carries the
reason was written for the "error" state alone.  So the reason was on
the card and not on the note, and the card said "the link is being made
again" without saying why.

The reason is carried by any state that is not a healthy one.

Run this once; it is atomic per file.
"""

from __future__ import annotations

import pathlib
import sys

TARGET = pathlib.Path(
    r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu"
    r"\campus_pu\integrations\whatsapp_link.py"
)

OLD = '''        if state == "error":
            # The bridge says **why** it failed, in its own words: "The
            # link to WhatsApp could not be made: Connection Failure".
            # A sentence that says only "the bridge could not be
            # started" is a sentence that says nothing, and the student
            # is left with no idea whether to wait, to press the button
            # again, or to look at their network.
            said = str(payload.get("error") or "").strip()
            note = said or STATES.get("error", "")
            if said:
                note = (
                    said + ". The bridge could not finish connecting to "
                    "WhatsApp from this machine, so the code never arrives. "
                    "Nothing was changed on your phone and nothing was sent "
                    "from it. The bridge keeps trying, so this clears itself "
                    "when the network comes back."
                )
'''

NEW = '''        # The bridge says **why** it failed, in its own words: "The link
        # to WhatsApp could not be made: Connection Failure".  A sentence
        # that says only "the bridge could not be started" is a sentence
        # that says nothing, and the student is left with no idea whether
        # to wait, to press the button again, or to look at their
        # network.
        #
        # It is carried by **any** state that is not a healthy one: the
        # bridge keeps trying now, so while it is trying the state is
        # "reconnecting", and the reason was on the card but not on the
        # note -- which said "the link is being made again" without
        # saying why.
        said = str(payload.get("error") or "").strip()
        if said and state != "connected":
            note = (
                said + ". The bridge could not finish connecting to "
                "WhatsApp from this machine, so the code never arrives. "
                "Nothing was changed on your phone and nothing was sent "
                "from it. The bridge keeps trying, so this clears itself "
                "when the network comes back."
            )
        elif state == "error":
            note = STATES.get("error", "")
'''


def main() -> int:
    raw = TARGET.read_bytes().decode("utf-8")
    if "elif state == \"error\":" in raw:
        print("already done")
        return 0
    text = raw.replace("\r\n", "\n")
    if OLD not in text:
        raise SystemExit("the file does not contain what was expected")
    text = text.replace(OLD, NEW, 1)
    # The file is LF, and it stays LF.
    TARGET.write_bytes(text.encode("utf-8"))
    print("the note carries the reason now")
    return 0


if __name__ == "__main__":
    sys.exit(main())
