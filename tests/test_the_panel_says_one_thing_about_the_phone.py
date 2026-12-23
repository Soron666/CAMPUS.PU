"""The panel must tell the student one thing about their phone.

There were three ways for it to tell them two:

* the card's badge said "not linked" while the connections list right
  beside it said "your phone is linked" -- two truths about one thing,
  and no way for the student to tell which was real;
* the "Show the code" button was turned off when it was pressed and
  was never turned on again, so after one press the button was dead
  for the rest of the panel's life;
* the note promised that the link "clears itself", which is not a
  thing the bridge can do on its own: the registration failed, the
  saved session was cleared, and WhatsApp wants a **new** device
  registration -- which means a code, and the code has to be scanned.

These are the tests that say so.
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from campus_pu.accounts import AccountStore
from campus_pu.config import Settings

WEB = Path(__file__).resolve().parents[1] / "campus_pu" / "api" / "web"


def settings_for(root: Path) -> Settings:
    settings = Settings.from_env(root=root)
    settings.accounts_db = root / "data" / "accounts.db"
    settings.accounts_key = root / "data" / "master.key"
    settings.phone_dir = root / "data" / "phone"
    return settings


def the_draw_function() -> str:
    """The function that draws the phone's card, out of the interface.

    It is read out of the file the browser is given, rather than
    copied here, so that the test is about the code that runs.
    """

    js = (WEB / "app.js").read_text(encoding="utf-8")
    start = js.index("function draw(data) {")
    depth = 0
    for index in range(start, len(js)):
        if js[index] == "{":
            depth += 1
        elif js[index] == "}":
            depth -= 1
            if depth == 0:
                return js[start : index + 1]
    raise AssertionError("the draw function has no end")


class TestThePhoneCardAndTheListAgree(unittest.TestCase):
    """The card and the connections list must not tell two stories."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.client, self.store = self._signed_in_with_a_phone()

    def tearDown(self):
        self.store.close()

    def _signed_in_with_a_phone(self):
        from fastapi.testclient import TestClient

        from campus_pu.api.app import create_app

        client = TestClient(create_app(settings_for(self.root)), base_url="http://localhost")
        response = client.post(
            "/signup",
            json={
                "name": "Soron",
                "email": "one@pu.edu.bd",
                "password": "hunter2hunter2",
            },
        )
        self.assertEqual(response.status_code, 200)
        client.post("/login", json={"email": "one@pu.edu.bd", "password": "hunter2hunter2"})

        store = AccountStore(
            settings_for(self.root).accounts_db,
            master_key=settings_for(self.root).accounts_key,
        )
        user = store.get_user_by_email("one@pu.edu.bd")
        self.assertIsNotNone(user)
        store.link_phone(user, account="+8801700000000")
        return client, store

    def test_the_two_surfaces_say_the_same_thing(self):
        """The card says whether the phone is linked.  So must the list."""

        card = self.client.get("/api/whatsapp/link").json()
        connectors = self.client.get("/me/connectors").json()["connectors"]
        self.assertIn("phone", connectors)
        self.assertEqual(
            connectors["phone"]["connected"],
            card["linked"],
            "the card says one thing about the phone and the list says another",
        )

    def test_the_record_is_still_reported(self):
        """The phone belongs to this account, and that must not be lost."""

        connectors = self.client.get("/me/connectors").json()["connectors"]
        phone = connectors["phone"]
        self.assertTrue(phone["recorded"])
        self.assertEqual(phone["account"], "+8801700000000")
        self.assertTrue(phone["state"])

    def test_a_phone_that_is_not_connected_says_so(self):
        """The list must not say "your phone is linked" when it is not."""

        connectors = self.client.get("/me/connectors").json()["connectors"]
        phone = connectors["phone"]
        if phone["connected"]:
            self.assertEqual(phone["hint"], "your phone is linked")
        else:
            self.assertIn("not connected right now", phone["hint"])
            self.assertIn("linked to this account", phone["hint"])


class TestTheButtonIsPressableAgain(unittest.TestCase):
    """A button that is shown has to be pressable."""

    def test_the_card_turns_the_button_on_again(self):
        """The button is turned off for the request, and on again after.

        It was turned off when it was pressed and only turned on again
        when the request *failed*, so one press killed it for good: the
        student could not ask for a code again without reloading the
        page, and a card with a dead button looks broken rather than
        busy.
        """

        draw = the_draw_function()
        self.assertIn("show.disabled = false;", draw)
        # And the button is shown again in the same breath.
        self.assertIn("show.hidden = false;", draw)

    def test_the_button_is_turned_off_only_while_it_is_working(self):
        """It is turned off for the request -- and that is all."""

        js = (WEB / "app.js").read_text(encoding="utf-8")
        card = js[js.index("function whatsappPhoneCard") :]
        self.assertIn("show.disabled = true;", card)


if __name__ == "__main__":
    unittest.main()
