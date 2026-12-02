"""The connections list must believe the card.

The card said "NOT LINKED" and the connections list, right beside it,
said "your phone is linked" -- and the list was the one that was
wrong.  It took the word "linked" from the *record*: this account owns
a phone on this machine.  It never asked whether the bridge was
talking to WhatsApp right now.

So the panel had two truths about one thing, and the student had no
way of telling which was real.  That is the same mistake the Google
window made, and the rule is the same: a panel that says "connected"
while the card beside it says "not connected" is worse than a panel
that says nothing.

So "connected" is the live truth -- the same word every other
connector uses -- and the record is reported beside it, so that the
fact that the phone belongs to this account is not lost.

Run this once; it is atomic per file.
"""

from __future__ import annotations

import pathlib
import sys

TARGET = pathlib.Path(
    r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu"
    r"\campus_pu\api\accounts.py"
)

OLD = '''        phone = store.connector_for(user, "phone")
        if phone:
            phone_extra = phone.get("extra") or {}
            status["phone"] = {
                "connected": True,
                "account": phone.get("account", ""),
                "connected_at": phone.get("connected_at", ""),
                "hint": "your phone is linked",
                "state": str(phone_extra.get("state", "") or ""),
            }
'''

NEW = '''        phone = store.connector_for(user, "phone")
        if phone:
            # Two facts, and they are not the same fact:
            #
            #   * the **record** -- this account owns a phone on this
            #     machine, and the number is the one it was linked with;
            #   * the **live link** -- whether the bridge is talking to
            #     WhatsApp right now, so that the messages are read.
            #
            # This said "your phone is linked" from the record alone,
            # while the card beside it said "not linked" from the live
            # link: two truths about one thing, and no way for the
            # student to tell which was real.
            #
            # So "connected" is the live truth -- it is the same word
            # every other connector uses -- and the record is reported
            # beside it, so that the fact that this phone belongs to
            # this account is not lost.
            live = accounts.whatsapp_link.status()
            linked = bool(live.linked)
            status["phone"] = {
                "connected": linked,
                "recorded": True,
                "account": phone.get("account", ""),
                "connected_at": phone.get("connected_at", ""),
                "state": live.state,
                "hint": (
                    "your phone is linked"
                    if linked
                    else "your phone is linked to this account, but it is not "
                    "connected right now"
                ),
            }
'''


def main() -> int:
    raw = TARGET.read_bytes().decode("utf-8")
    if '"recorded": True' in raw:
        print("already done")
        return 0
    text = raw.replace("\r\n", "\n")
    if text.count(OLD) != 1:
        raise SystemExit("the file does not contain what was expected")
    text = text.replace(OLD, NEW, 1)
    # The file is CRLF, and it stays CRLF.
    TARGET.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    print("the connections list believes the card now")
    return 0


if __name__ == "__main__":
    sys.exit(main())
