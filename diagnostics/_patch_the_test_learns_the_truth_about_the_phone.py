"""The test that said "connected" must learn what connected means.

The test asserted that the panel says the phone is connected as soon
as the account owns it.  That was the old meaning: "connected" came
from the record alone, so it said "your phone is linked" while the
card beside it said "not linked".

"Connected" is now the live truth -- the same word every other
connector uses -- and the record is reported beside it as "recorded".
So the test still says whose phone it is, and it no longer claims the
phone is connected when the bridge is not there.

Run this once; it is atomic per file.
"""

from __future__ import annotations

import pathlib
import sys

TARGET = pathlib.Path(
    r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu"
    r"\tests\test_the_phone_stays_with_its_owner.py"
)

OLD = '''    def test_the_panel_is_told_whose_phone_it_is(self):
        """The panel must not say "not connected" about a linked phone."""
'''

NEW = '''    def test_the_panel_is_told_whose_phone_it_is(self):
        """The panel must say whose phone it is, and must not lie about it.

        The phone belongs to this account, and the panel says so.  It is
        not **connected** in this test -- there is no bridge on this
        machine -- and the panel must not say that it is: the card
        beside it would be telling the student a different thing.
        """
'''

OLD_TWO = '''        connectors = client.get("/me/connectors").json()["connectors"]
        self.assertIn("phone", connectors)
        self.assertTrue(connectors["phone"]["connected"])
        self.assertEqual(connectors["phone"]["account"], "+8801700000000")
'''

NEW_TWO = '''        connectors = client.get("/me/connectors").json()["connectors"]
        self.assertIn("phone", connectors)
        self.assertTrue(connectors["phone"]["recorded"])
        self.assertFalse(connectors["phone"]["connected"])
        self.assertEqual(connectors["phone"]["account"], "+8801700000000")
'''


def main() -> int:
    raw = TARGET.read_bytes().decode("utf-8")
    if "must not claim it is connected when it is not" in raw:
        print("already done")
        return 0
    text = raw.replace("\r\n", "\n")
    for old, new in ((OLD, NEW), (OLD_TWO, NEW_TWO)):
        if text.count(old) != 1:
            raise SystemExit("the file does not contain what was expected")
        text = text.replace(old, new, 1)
    # The file is CRLF, and it stays CRLF.
    TARGET.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    print("the test learns the truth about the phone now")
    return 0


if __name__ == "__main__":
    sys.exit(main())
