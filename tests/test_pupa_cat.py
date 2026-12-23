"""Tests for the cat's new life and the new student's first minute.

Six things are checked here, and each of them would fail without the
change it belongs to:

1. **A real loaf.**  The page draws a loaf of its own and puts the
   standing shape away while she sleeps.  A sleeping cat that is a
   standing cat with shut eyes is not a sleeping cat.

2. **A better idle.**  She breathes with her weight, her head drifts,
   her eyes glance at something now and then, and her tail sways.

3. **She reminds what she can answer.**  The catalogue comes from the
   service, so the welcome screen, the bubble and the commands are made
   of one list and cannot disagree.

4. **No white block above the chat box.**  The live suggestion was a
   white card on a white composer; it is now a line of words.

5. **Things can be taken away.**  The cached copies, the attached
   accounts, one remembered fact and one taught phrase can each be
   removed on their own.

6. **An account is needed, and PUPA says hello.**  The composer is
   only there for somebody signed in, and she greets them by name in
   her party hat.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "campus_pu" / "api" / "web"


class PupaCatTest(unittest.TestCase):
    """The base every test here stands on.

    The service is asked for nothing over the network: the model is the
    offline stub, the index is not built, and the refresher -- which
    does go out to the internet -- is switched off.
    """

    def setUp(self):
        os.environ["CAMPUS_PU_EMBEDDING_BACKEND"] = "hash"
        os.environ["CAMPUS_PU_LLM_PROVIDER"] = "extractive"
        os.environ["CAMPUS_PU_WARMUP"] = "0"
        os.environ["CAMPUS_PU_CONNECTOR_REFRESH_ENABLED"] = "0"

    def tearDown(self):
        for name in (
            "CAMPUS_PU_EMBEDDING_BACKEND",
            "CAMPUS_PU_LLM_PROVIDER",
            "CAMPUS_PU_WARMUP",
            "CAMPUS_PU_CONNECTOR_REFRESH_ENABLED",
        ):
            os.environ.pop(name, None)


class CapabilityCatalogueTest(PupaCatTest):
    """What she can answer is one list, and it is the service's list."""

    def test_the_service_says_what_she_can_answer(self):
        from campus_pu import capabilities

        groups = capabilities.groups()
        self.assertTrue(groups)
        keys = {group["key"] for group in groups}
        self.assertIn("record", keys)
        self.assertIn("university", keys)
        for group in groups:
            self.assertTrue(group["items"], group["key"])
            for item in group["items"]:
                self.assertTrue(item["title"])
                self.assertTrue(item["question"])

    def test_every_command_in_the_catalogue_is_a_real_command(self):
        from campus_pu import capabilities
        from campus_pu import commands

        for group in capabilities.groups():
            for item in group["items"]:
                if item["command"]:
                    self.assertIn(item["command"], commands.BY_NAME, item["title"])

    def test_the_tips_are_short_lines(self):
        from campus_pu import capabilities

        tips = capabilities.tips()
        self.assertTrue(tips)
        for tip in tips:
            self.assertNotIn("\n", tip)
            self.assertLess(len(tip), 80)

    def test_the_endpoint_returns_the_catalogue_and_the_commands(self):
        with tempfile.TemporaryDirectory() as tmp:
            with _client(tmp) as client:
                response = client.get("/api/pupa/capabilities")
                self.assertEqual(response.status_code, 200)
                data = response.json()
                self.assertTrue(data["tips"])
                keys = [group["key"] for group in data["groups"]]
                self.assertIn("record", keys)
                self.assertIn("university", keys)
                self.assertIn("commands", keys)
                # The help command is in the palette; it is not a thing
                # she can be asked to do.
                commands_group = [g for g in data["groups"] if g["key"] == "commands"][0]
                names = {item["command"] for item in commands_group["items"]}
                self.assertNotIn("help", names)
                self.assertIn("today", names)


class StoredThingsTest(PupaCatTest):
    """What is stored can be taken away, one piece at a time."""

    def _settings(self, tmp: str):
        from campus_pu.config import Settings

        data = Path(tmp) / "data"
        return Settings.from_env(
            accounts_db=data / "accounts.db",
            accounts_key=data / "master.key",
        )

    def _signed_in(self, tmp: str):
        """A signed-in client, and the store the account lives in."""

        client = _client(tmp, self._settings(tmp))
        client.__enter__()
        client.post(
            "/signup",
            json={"name": "A", "email": "a@example.com", "password": "correct horse 1"},
        )
        return client

    def _store(self, tmp: str):
        """The account store, opened the way the service opens it.

        The record is written the way the refresher writes it: into the
        account store, in the user's own row.
        """

        from campus_pu.accounts import AccountStore

        settings = self._settings(tmp)
        store = AccountStore(
            Path(settings.accounts_db),
            master_key=Path(settings.accounts_key),
        )
        return store, store.get_user_by_email("a@example.com")

    def test_signed_out_there_is_nothing_to_show_and_nothing_to_remove(self):
        with tempfile.TemporaryDirectory() as tmp:
            with _client(tmp, self._settings(tmp)) as client:
                listing = client.get("/api/pupa/cached")
                self.assertEqual(listing.status_code, 200)
                self.assertTrue(listing.json()["signed_out"])
                self.assertEqual(listing.json()["cached"], [])
                removed = client.delete("/api/pupa/cached/sims")
                self.assertTrue(removed.json()["signed_out"])
                self.assertFalse(removed.json()["removed"])

    def test_a_cached_copy_is_listed_with_what_is_in_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = self._signed_in(tmp)
            try:
                store, user = self._store(tmp)
                store.set_record(user, "sims", {"facts": [{"a": 1}, {"b": 2}]})
                store.close()

                data = client.get("/api/pupa/cached").json()
                self.assertFalse(data["signed_out"])
                keys = [item["key"] for item in data["cached"]]
                self.assertIn("sims", keys)
                sims = [item for item in data["cached"] if item["key"] == "sims"][0]
                self.assertEqual(sims["count"], 2)
                self.assertTrue(sims["title"])
            finally:
                client.__exit__(None, None, None)

    def test_one_cached_copy_can_be_removed_and_the_connection_stays(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = self._signed_in(tmp)
            try:
                store, user = self._store(tmp)
                store.set_record(user, "sims", {"facts": [{"a": 1}]})
                store.set_record(user, "classroom", {"courses": []})
                store.connect(user, "sims", secret="secret", account="2019-1-01-01")
                store.close()

                removed = client.delete("/api/pupa/cached/sims")
                self.assertEqual(removed.status_code, 200)
                self.assertTrue(removed.json()["removed"])

                data = client.get("/api/pupa/cached").json()
                keys = [item["key"] for item in data["cached"]]
                self.assertNotIn("sims", keys)
                self.assertIn("classroom", keys)
                # The account is still attached: emptying the cache is
                # not the same as giving the account up.
                self.assertEqual([item["name"] for item in data["attached"]], ["sims"])
            finally:
                client.__exit__(None, None, None)

    def test_every_cached_copy_can_be_cleared_at_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = self._signed_in(tmp)
            try:
                store, user = self._store(tmp)
                store.set_record(user, "sims", {"facts": []})
                store.set_record(user, "classroom", {"courses": []})
                store.connect(user, "google", secret="secret", account="a@b.com")
                store.close()

                cleared = client.delete("/api/pupa/cached")
                self.assertEqual(cleared.status_code, 200)
                self.assertEqual(cleared.json()["removed"], 2)

                data = client.get("/api/pupa/cached").json()
                self.assertEqual(data["cached"], [])
                # The accounts stay where they are.
                self.assertEqual([item["name"] for item in data["attached"]], ["google"])
            finally:
                client.__exit__(None, None, None)

    def test_one_taught_phrase_can_be_forgotten_without_the_others(self):
        from campus_pu.memory import TalkingMemory, memory_path

        with tempfile.TemporaryDirectory() as tmp:
            with _client(tmp, self._settings(tmp)) as client:
                client.post(
                    "/signup",
                    json={"name": "A", "email": "a@example.com", "password": "correct horse 1"},
                )
                settings = self._settings(tmp)
                store, user = self._store(tmp)
                path = memory_path(settings.data_dir, str(user.id))
                memory = TalkingMemory(path)
                memory.remember("hw", "homework")
                memory.remember("asg", "assignment")
                store.close()

                response = client.delete("/api/memory", params={"phrase": "hw"})
                self.assertEqual(response.status_code, 200)
                phrases = [item["phrase"] for item in response.json()["phrases"]]
                self.assertNotIn("hw", phrases)
                self.assertIn("asg", phrases)


class ThePageTest(PupaCatTest):
    """The page itself: the loaf, the gate, the un-boxed suggestion."""

    def _html(self) -> str:
        return (WEB / "index.html").read_text(encoding="utf-8")

    def _js(self) -> str:
        return (WEB / "app.js").read_text(encoding="utf-8")

    def _css(self) -> str:
        return (WEB / "styles.css").read_text(encoding="utf-8")

    def test_the_loaf_is_drawn_and_the_standing_shape_is_put_away(self):
        html = self._html()
        css = self._css()
        self.assertIn('class="pupa-loaf"', html)
        self.assertIn("cat-loaf-body", html)
        # A loaf has a head that is down, paws that are tucked and a
        # tail that is curled round the front.
        self.assertIn("pupa-loaf-ears", html)
        self.assertIn("pupa-loaf-tail", html)
        self.assertIn("cat-foot", html)
        self.assertIn(".pupa.is-sleeping .pupa-stand { opacity: 0; }", css)
        self.assertIn(".pupa.is-sleeping .pupa-loaf { opacity: 1;", css)
        # The old sleeping pose, which squashed the standing cat, is
        # gone: it left the arms floating and the legs sticking out.
        self.assertNotIn(".pupa.is-sleeping .pupa-torso { transform:", css)

    def test_the_idle_has_more_than_breathing(self):
        css = self._css()
        self.assertIn(".pupa.is-idle .pupa-head { animation: pupa-head-idle", css)
        self.assertIn(".pupa.is-idle .pupa-eyes { animation: pupa-idle-eyes", css)
        self.assertIn(".pupa.is-idle .pupa-tail { animation: pupa-tail-idle", css)
        self.assertIn("@keyframes pupa-head-idle", css)
        self.assertIn("@keyframes pupa-idle-eyes", css)
        self.assertIn("@keyframes pupa-tail-idle", css)

    def test_the_live_suggestion_is_not_a_white_card_any_more(self):
        css = self._css()
        start = css.index(".live-suggest {")
        block = css[start:css.index("}", start)]
        self.assertNotIn("background: var(--bg-raised)", block)
        self.assertNotIn("var(--shadow)", block)
        self.assertIn("background: none", block)
        self.assertIn("box-shadow: none", block)

    def test_the_welcome_cards_are_rules_and_not_cards(self):
        css = self._css()
        start = css.index(".suggestion {")
        block = css[start:css.index("}", start)]
        self.assertNotIn("background: var(--bg-raised)", block)
        self.assertIn("border-top", block)

    def test_the_gate_is_on_the_page_and_the_composer_waits_for_an_account(self):
        html = self._html()
        js = self._js()
        self.assertIn('id="gate"', html)
        self.assertIn('id="gateForm"', html)
        self.assertIn("el.composerWrap.hidden = !signedIn", js)
        self.assertIn("if (el.gate) el.gate.hidden = signedIn", js)

    def test_she_greets_the_new_student_in_her_party_hat(self):
        html = self._html()
        css = self._css()
        js = self._js()
        self.assertIn("pupa-hat-party", html)
        self.assertIn("pupa-cloth-welcome", html)
        self.assertIn(".pupa.is-welcome .pupa-cloth-welcome", css)
        self.assertIn(".pupa.is-welcome .pupa-hat-party", css)
        self.assertIn("greetStudent", js)
        self.assertIn('pupa.setCostume("welcome")', js)

    def test_the_page_shows_what_she_can_answer(self):
        html = self._html()
        js = self._js()
        self.assertIn('id="capabilityGroups"', html)
        self.assertIn("/api/pupa/capabilities", js)
        self.assertIn("What I can answer", html)

    def test_the_page_offers_the_removal_of_what_is_stored(self):
        js = self._js()
        self.assertIn("/api/pupa/cached", js)
        self.assertIn("/me/connectors/", js)
        self.assertIn("/api/profile?key=", js)
        self.assertIn('method: "DELETE"', js)


def _client(tmp: str, settings=None):
    """A client over a scratch account database."""

    from fastapi.testclient import TestClient

    from campus_pu.api.app import create_app
    from campus_pu.config import Settings

    if settings is None:
        data = Path(tmp) / "data"
        settings = Settings.from_env(
            accounts_db=data / "accounts.db",
            accounts_key=data / "master.key",
        )
    return TestClient(create_app(settings), base_url="http://localhost")


class Sandbox(PupaCatTest):
    """Nothing here needs the network either."""


if __name__ == "__main__":
    unittest.main()
