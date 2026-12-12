"""The phone is what connects WhatsApp.

The student said: *"remove this whatsapp part because my phone is what
connects the whatsapp so this is not needed"*.

The panel had **two** doors to WhatsApp: the phone, which the student
links by scanning a code, and a Meta business account, which the
student pasted a phone number id and a permanent access token into.
The second one is a door to the same place by a longer road, it asks
the student for a secret they do not have, and it is the door that
asks for a token that never expires.

So the Meta card is gone and the card that links the phone stays.  The
student is to have **one** door to WhatsApp, and it is the door their
own phone opens.

Run:
    python run_tests.py
"""

from __future__ import annotations

import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "campus_pu" / "api" / "web"


def the_account_panel() -> str:
    """The function that draws the account panel, out of the interface.

    It is read out of the file the browser is given, rather than copied
    here, so that the test is about the code that runs.
    """

    js = (WEB / "app.js").read_text(encoding="utf-8")
    start = js.index("function renderAccountPanel() {")
    depth = 0
    for index in range(start, len(js)):
        if js[index] == "{":
            depth += 1
        elif js[index] == "}":
            depth -= 1
            if depth == 0:
                return js[start : index + 1]
    raise AssertionError("the account panel has no end")


class TestTheMetaCardIsGone(unittest.TestCase):
    """There is one door to WhatsApp, and it is the phone."""

    def setUp(self):
        self.panel = the_account_panel()
        self.js = (WEB / "app.js").read_text(encoding="utf-8")

    def test_the_panel_asks_for_no_phone_number_id(self):
        self.assertNotIn("phoneNumberId", self.panel)
        self.assertNotIn("Phone number id", self.panel)

    def test_the_panel_asks_for_no_permanent_access_token(self):
        self.assertNotIn("Permanent access token", self.panel)
        self.assertNotIn("whatsappToken", self.panel)

    def test_the_panel_has_no_whatsapp_business_account_card(self):
        """The card is not renamed and hidden: it is not there."""

        self.assertNotIn('connectorCard(\n      "whatsapp"', self.panel)

    def test_the_card_that_links_the_phone_is_still_there(self):
        """The one door that is left is the one the student opens with
        their own phone."""

        self.assertIn("whatsappPhoneCard()", self.panel)

    def test_the_panel_says_why_the_phone_is_the_way(self):
        """The student is told the door is the phone, so that the missing
        card is a decision and not a fault."""

        self.assertIn("The phone is what connects WhatsApp.", self.panel)


class TestThePhoneCardIsWhole(unittest.TestCase):
    """What is left has to work."""

    def setUp(self):
        self.js = (WEB / "app.js").read_text(encoding="utf-8")

    def test_the_card_links_the_phone(self):
        self.assertIn("function whatsappPhoneCard()", self.js)
        self.assertIn("/api/whatsapp/link", self.js)

    def test_the_card_can_give_a_code_and_take_one_away(self):
        self.assertIn('api("/api/whatsapp/link", { method: "DELETE" })', self.js)


if __name__ == "__main__":
    unittest.main()
