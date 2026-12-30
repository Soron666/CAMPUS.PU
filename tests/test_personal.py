"""The personal layer: accounts, scoping, and the student's own record.

These are the tests that matter most for the personal assistant, because
the failure they guard against is not a wrong answer -- it is *somebody
else's* answer.  A student must never be shown another student's
attendance, and a connector must never be pointed at an account that is
not the signed-in one.
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from campus_pu.accounts import (
    AccountStore,
    clear_session_cookie,
    hash_password,
    read_session_cookie,
    session_cookie,
    verify_password,
)
from campus_pu.config import Settings
from campus_pu.corpus.models import Chunk, Document
from campus_pu.corpus.store import CorpusIndex
from campus_pu.grounding.answerer import GroundedAssistant
from campus_pu.grounding.citations import verify_citations
from campus_pu.integrations import whatsapp as whatsapp_api
from campus_pu.llm.provider import ExtractiveProvider, LLMProvider, LLMResult
from campus_pu.personal import (
    PersonalContext,
    PersonalResolver,
    PersonalSource,
    _is_personal,
    asked_question,
    detect_topics,
    share_to_whatsapp,
)
from campus_pu.retrieval.hybrid import HybridRetriever
from campus_pu.secrets import encrypt, decrypt, mask
from campus_pu.textproc import content_tokens


# ----------------------------------------------------------------------
# helpers
# ----------------------------------------------------------------------


class FakeProvider(LLMProvider):
    """A provider that answers with a fixed line."""

    name = "fake"

    def __init__(self, text: str = ""):
        super().__init__("fake-1")
        self.text = text
        self.prompts: list[str] = []

    def generate(self, prompt, *, system="", temperature=0.1, max_tokens=900):
        self.prompts.append(prompt)
        return LLMResult(text=self.text, ok=True, provider=self.name, model=self.model)


def make_index() -> CorpusIndex:
    """A corpus that knows nothing about any one student."""

    body = (
        "The attendance policy of the University requires a student to "
        "attend at least 75 percent of the classes held in a subject."
    )
    chunk = Chunk(
        chunk_id="doc-1#0000",
        doc_id="doc-1",
        title="Academic Policy",
        text=body,
        ordinal=0,
        page=2,
        section="Attendance",
        tokens=content_tokens(body),
    )
    document = Document(doc_id="doc-1", title="Academic Policy", path="x", page_count=4)
    return CorpusIndex(documents=[document], chunks=[chunk], embeddings=None, manifest={})


def make_assistant(provider: FakeProvider | None = None) -> GroundedAssistant:
    settings = Settings.from_env(root=tempfile.mkdtemp())
    retriever = HybridRetriever(make_index(), settings)
    return GroundedAssistant(retriever, provider or FakeProvider(), settings)


def make_store() -> AccountStore:
    folder = Path(tempfile.mkdtemp())
    return AccountStore(folder / "accounts.db", master_key=folder / "master.key")


# ----------------------------------------------------------------------


class TestPersonalDetection(unittest.TestCase):
    """Which questions are about the student, and which are about the university."""

    def test_a_fragment_is_the_question_it_means(self):
        # "classroom new" is two words and no question mark.  A model
        # that cannot read a fragment decides it does not know what is
        # being asked, and it declines -- with the answer in its hand.
        self.assertEqual(
            asked_question("classroom new"),
            "What is the newest post in each of my Google Classroom courses?",
        )
        self.assertEqual(
            asked_question("whatsapp latest"),
            "What is the newest message in each of my WhatsApp groups?",
        )

    def test_a_real_question_is_left_alone(self):
        for question in (
            "What is new in the classroom?",
            "What is the attendance policy?",
            "How much have I missed?",
            "CSE437 final exam syllabus",
        ):
            self.assertEqual(asked_question(question), question)

    def test_topic_detection(self):
        self.assertIn("attendance", detect_topics("How much have I missed?"))
        self.assertIn("results", detect_topics("What are my results?"))
        self.assertIn("fees", detect_topics("Do I have any dues?"))

    def test_first_person_is_personal(self):
        for question in (
            "What is my attendance?",
            "How much have I missed?",
            "Do I have classes today?",
            "What is my CGPA?",
            "Show me my results.",
        ):
            self.assertTrue(_is_personal(question), question)

    def test_policy_question_is_not_personal(self):
        # The policy is the university's, and no SIMS record contains it.
        # Reading the student's account for this would be a wasted fetch
        # and, worse, would put their own numbers in the answer.
        for question in (
            "What is the attendance policy?",
            "What are the rules for attendance?",
            "How is the CGPA calculated?",
            "What is the eligibility criteria for the waiver?",
            "What does the examination regulation say?",
        ):
            self.assertFalse(_is_personal(question), question)

    def test_university_question_is_not_personal(self):
        self.assertFalse(_is_personal("What is the tuition fee for the BSc in CSE programme?"))
        self.assertFalse(_is_personal("Who is the chairman of the CSE department?"))


class TestPersonalAnswering(unittest.TestCase):
    """The student's own record, as evidence."""

    def _context(self) -> PersonalContext:
        context = PersonalContext(topics=["attendance"])
        context.sources.append(
            PersonalSource(
                label="P1",
                title="Your SIMS record: attendance",
                text="Your SIMS record -- attendance\nAttendance: 87 percent\nClasses missed: 4",
                origin="SIMS",
                account="soron@pu.edu.bd",
                locator="SIMS attendance",
            )
        )
        return context

    def test_personal_source_becomes_a_p_label(self):
        assistant = make_assistant()
        prepared = assistant._prepare("What is my attendance?", personal=self._context())
        self.assertIn("P1", prepared.source_map)
        self.assertIn("[P1]", prepared.prompt)
        self.assertNotIn("[S1]\nYour SIMS record", prepared.prompt)

    def test_personal_source_carries_the_personal_authority(self):
        assistant = make_assistant()
        prepared = assistant._prepare("What is my attendance?", personal=self._context())
        payload = prepared.source_payloads[0]
        self.assertEqual(payload["authority"], "personal")
        self.assertEqual(payload["label"], "P1")

    def test_citation_to_a_personal_source_is_valid(self):
        report = verify_citations(
            "Your attendance is 87 percent. [P1]",
            {"P1": "Attendance: 87 percent"},
        )
        self.assertEqual(report.total, 1)
        self.assertEqual(report.invalid_labels, [])
        self.assertGreaterEqual(report.accuracy, 1.0)

    def test_a_personal_question_is_answered_even_when_the_corpus_is_silent(self):
        # The corpus has nothing about *this* student's attendance, and
        # it must not refuse: the student's own record is the evidence.
        provider = FakeProvider("Your attendance is 87 percent. [P1]")
        assistant = make_assistant(provider)
        answer = assistant.ask("What is my attendance?", personal=self._context())
        self.assertFalse(answer.refused)
        self.assertTrue(answer.personal)
        self.assertIn("87 percent", answer.text)

    def test_a_university_question_without_the_corpus_is_still_refused(self):
        assistant = make_assistant()
        answer = assistant.ask("What is the hostel fee for the winter session?")
        self.assertTrue(answer.refused)

    def test_the_extractive_provider_reads_a_personal_source(self):
        # The fallback answerer parses the prompt's source blocks.  If it
        # only understood [S..], a personal record would be silently
        # dropped and the answer would come from the corpus only.
        from campus_pu.llm.provider import extract_sources_block

        prompt = "SOURCES:\n[P1]\nYour attendance is 87 percent.\nEND SOURCES"
        sources = extract_sources_block(prompt)
        self.assertEqual(len(sources), 1)
        self.assertEqual(sources[0][0], "P1")

    def test_the_prompt_explains_what_a_personal_source_is(self):
        assistant = make_assistant()
        prepared = assistant._prepare("What is my attendance?", personal=self._context())
        self.assertIn("student's own records", prepared.prompt)

    def test_the_prompt_is_unchanged_without_a_personal_source(self):
        # With no personal evidence the prompt must stay byte-for-byte
        # what it was, so the measured behaviour of the corpus-only
        # assistant does not move.
        assistant = make_assistant()
        prepared = assistant._prepare("What is the attendance policy?")
        self.assertNotIn("own records", prepared.prompt)


class TestAccountStore(unittest.TestCase):
    """Passwords, sessions, and the scoping rule."""

    def test_password_round_trip(self):
        stored = hash_password("correct horse battery")
        self.assertTrue(verify_password("correct horse battery", stored))
        self.assertFalse(verify_password("wrong horse battery", stored))

    def test_a_short_password_is_refused(self):
        with self.assertRaises(ValueError):
            hash_password("short")

    def test_the_password_is_not_stored_in_the_clear(self):
        store = make_store()
        store.create_user(name="Soron", email="s@pu.edu.bd", password="hunter2hunter2")
        row = store._connection.execute(
            "SELECT password FROM users WHERE email = ?", ("s@pu.edu.bd",)
        ).fetchone()
        self.assertNotIn("hunter2hunter2", row["password"])
        self.assertTrue(row["password"].startswith("pbkdf2_sha256$"))

    def test_a_credential_is_encrypted_at_rest(self):
        store = make_store()
        user = store.create_user(name="Soron", email="s@pu.edu.bd", password="hunter2hunter2")
        store.connect(user, "sims", secret="my-sims-password", account="soron")
        row = store._connection.execute(
            "SELECT secret FROM connectors WHERE user_id = ?", (user.id,)
        ).fetchone()
        self.assertNotIn("my-sims-password", row["secret"])
        # ... and it comes back out through the one accessor.
        self.assertEqual(store.connector_for(user, "sims")["secret"], "my-sims-password")

    def test_one_account_cannot_reach_another_accounts_record(self):
        store = make_store()
        first = store.create_user(name="A", email="a@pu.edu.bd", password="password123")
        second = store.create_user(name="B", email="b@pu.edu.bd", password="password123")
        store.connect(first, "sims", secret="a's-password", account="a")
        store.connect(second, "sims", secret="b's-password", account="b")

        self.assertEqual(store.connector_for(first, "sims")["secret"], "a's-password")
        self.assertEqual(store.connector_for(second, "sims")["secret"], "b's-password")
        # The decisive one: the accessor is asked for the *first* user,
        # and it must never hand back the second user's secret.
        self.assertNotIn("b's-password", str(store.connector_for(first, "sims")))

    def test_a_record_belongs_to_its_owner(self):
        store = make_store()
        first = store.create_user(name="A", email="a@pu.edu.bd", password="password123")
        second = store.create_user(name="B", email="b@pu.edu.bd", password="password123")
        store.set_record(first, "sims", {"facts": [{"section": "attendance", "label": "A", "value": "87"}]})
        self.assertIsNone(store.get_record(second, "sims"))
        self.assertEqual(len(store.get_record(first, "sims")["facts"]), 1)

    def test_a_session_token_is_stored_hashed(self):
        store = make_store()
        user = store.create_user(name="Soron", email="s@pu.edu.bd", password="hunter2hunter2")
        token = store.start_session(user)
        self.assertNotIn(token, str(list(store._connection.execute("SELECT * FROM sessions"))))
        self.assertEqual(store.user_for_token(token).id, user.id)

    def test_a_session_can_be_ended(self):
        store = make_store()
        user = store.create_user(name="Soron", email="s@pu.edu.bd", password="hunter2hunter2")
        token = store.start_session(user)
        store.end_session(token)
        self.assertIsNone(store.user_for_token(token))

    def test_the_cookie_is_http_only(self):
        cookie = session_cookie("abc123")
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Lax", cookie)
        self.assertIn("campus_pu_session=abc123", cookie)

    def test_the_cookie_can_be_read_back(self):
        self.assertEqual(read_session_cookie("a=b; campus_pu_session=xyz"), "xyz")
        self.assertEqual(read_session_cookie([("campus_pu_session", "xyz")]), "xyz")
        self.assertEqual(read_session_cookie("nothing=here"), "")
        self.assertEqual(read_session_cookie(None), "")

    def test_the_cookie_can_be_cleared(self):
        self.assertIn("Max-Age=0", clear_session_cookie())

    def test_a_wrong_password_says_nothing_about_which_half_was_wrong(self):
        store = make_store()
        store.create_user(name="Soron", email="s@pu.edu.bd", password="hunter2hunter2")
        with self.assertRaises(ValueError) as wrong_email:
            store.authenticate("nobody@pu.edu.bd", "hunter2hunter2")
        with self.assertRaises(ValueError) as wrong_password:
            store.authenticate("s@pu.edu.bd", "something else")
        self.assertEqual(str(wrong_email.exception), str(wrong_password.exception))


class TestSecrets(unittest.TestCase):
    """The encryption at rest."""

    def test_round_trip(self):
        key = b"k" * 32
        cipher = encrypt("hunter2hunter2", key)
        self.assertNotIn("hunter2", cipher)
        self.assertEqual(decrypt(cipher, key), "hunter2hunter2")

    def test_a_tampered_ciphertext_is_refused(self):
        key = b"k" * 32
        cipher = encrypt("hunter2hunter2", key)
        broken = cipher[:-4] + ("0000" if not cipher.endswith("0000") else "1111")
        with self.assertRaises(ValueError):
            decrypt(broken, key)

    def test_a_different_key_does_not_decrypt(self):
        cipher = encrypt("hunter2hunter2", b"k" * 32)
        with self.assertRaises(ValueError):
            decrypt(cipher, b"j" * 32)

    def test_the_mask_shows_two_characters_each_end_and_no_more(self):
        value = "soron.islam"
        masked = mask(value)
        self.assertTrue(masked.startswith("so"))
        self.assertTrue(masked.endswith("am"))
        self.assertEqual(len(masked), len(value))
        self.assertNotIn("ron.isla", masked)
        self.assertEqual(mask("ab"), "••")
        self.assertEqual(mask(""), "")


class TestResolverScoping(unittest.TestCase):
    """The resolver only ever reads the signed-in student's own record."""

    def test_no_user_means_no_evidence(self):
        resolver = PersonalResolver(account_store=make_store(), user=None)
        context = resolver.collect("What is my attendance?")
        self.assertTrue(context.empty())

    def test_a_policy_question_reaches_no_connector(self):
        store = make_store()
        user = store.create_user(name="Soron", email="s@pu.edu.bd", password="hunter2hunter2")
        store.connect(user, "sims", secret="p", account="soron")

        called = []

        def fetch(credentials):
            called.append(credentials)
            return {"facts": []}

        resolver = PersonalResolver(
            account_store=store, user=user, fetch_sims=fetch
        )
        context = resolver.collect("What is the attendance policy?")
        self.assertEqual(called, [])
        self.assertTrue(context.empty())

    def test_a_question_for_another_students_record_reaches_no_connector(self):
        store = make_store()
        user = store.create_user(name="Soron", email="s@pu.edu.bd", password="hunter2hunter2")
        store.connect(user, "sims", secret="p", account="soron")
        called = []

        def fetch(credentials):
            called.append(credentials)
            return {"facts": []}

        resolver = PersonalResolver(account_store=store, user=user, fetch_sims=fetch)
        context = resolver.collect("What is my friend's grade?")
        self.assertEqual(called, [])
        self.assertTrue(context.empty())

    def test_a_personal_question_reaches_the_connector(self):
        store = make_store()
        user = store.create_user(name="Soron", email="s@pu.edu.bd", password="hunter2hunter2")
        store.connect(user, "sims", secret="the-real-password", account="soron")

        seen = []

        def fetch(credentials):
            seen.append(credentials["secret"])
            return {
                "facts": [
                    {
                        "section": "attendance",
                        "label": "Attendance",
                        "value": "87 percent",
                        "source": "soron",
                    }
                ]
            }

        resolver = PersonalResolver(account_store=store, user=user, fetch_sims=fetch)
        context = resolver.collect("What is my attendance?")
        self.assertEqual(seen, ["the-real-password"])
        self.assertEqual(len(context.sources), 1)
        self.assertEqual(context.sources[0].label, "P1")
        self.assertIn("87 percent", context.sources[0].text)

    def test_an_unconnected_account_is_told_so(self):
        store = make_store()
        user = store.create_user(name="Soron", email="s@pu.edu.bd", password="hunter2hunter2")
        resolver = PersonalResolver(account_store=store, user=user)
        context = resolver.collect("What is my attendance?")
        self.assertTrue(context.empty())
        self.assertTrue(any("SIMS is not connected" in note for note in context.notes))

    def test_the_record_is_read_once_while_it_is_fresh(self):
        # A personal question took twenty to thirty seconds because the
        # record was signed in for twice -- once by the pull before the
        # answer and once by the collection that follows it -- and the
        # question after that signed in a third time.  So a reading
        # that is fresh is used as it stands, and a reading older than
        # the source's own interval is read live again, as it always
        # was.  See tests/test_the_fresh_record_is_used.py.
        #
        # Within one question the record is still read **once**: a
        # question that needs the record twice is a question that
        # signs in twice.
        store = make_store()
        user = store.create_user(name="Soron", email="s@pu.edu.bd", password="hunter2hunter2")
        store.connect(user, "sims", secret="p", account="soron")

        calls = []

        def fetch(credentials):
            calls.append(credentials["account"])
            return {
                "facts": [
                    {"section": "attendance", "label": "Attendance", "value": "87 percent",
                     "source": "soron"}
                ],
                "_fetched_at": 0,
            }

        first = PersonalResolver(account_store=store, user=user, fetch_sims=fetch)
        first.collect("What is my attendance?")
        self.assertEqual(len(calls), 1, f"the record was read {len(calls)} times")

        # The reading the first question kept is fresh, so the second
        # question does not sign in again for the same pages.
        second = PersonalResolver(account_store=store, user=user, fetch_sims=fetch)
        second.collect("What is my attendance?")
        self.assertEqual(
            len(calls), 1, "the second question signed in for a fresh record"
        )


class TestTheHttpSurface(unittest.TestCase):
    """The endpoints, end to end, without a model or a network.

    The answerer's flags are not enough on their own: the HTTP layer has
    its own response model, and a field that the model does not declare
    is a field that is silently dropped on the way to the caller.  The
    notes about a missing connection are how a student finds out that
    their SIMS is not connected, so they have to survive the trip.
    """

    def setUp(self):
        from fastapi.testclient import TestClient

        from campus_pu.api.app import create_app
        from campus_pu.corpus.store import IndexStore

        settings = Settings.from_env()
        if not IndexStore(settings).exists():
            self.skipTest("the corpus has not been indexed yet")
        settings.llm_provider = "extractive"
        folder = Path(tempfile.mkdtemp())
        settings.accounts_db = folder / "accounts.db"
        settings.accounts_key = folder / "master.key"
        self.client = TestClient(create_app(settings), base_url="http://localhost")

    def test_the_sign_up_and_login_round_trip(self):
        response = self.client.post(
            "/signup",
            json={"name": "Soron", "email": "soron@pu.edu.bd", "password": "hunter2hunter2"},
        )
        self.assertEqual(response.status_code, 200, response.text[:200])
        self.assertEqual(self.client.get("/me").json()["signed_in"], True)
        self.assertEqual(self.client.post("/logout").status_code, 200)
        self.assertEqual(self.client.get("/me").json()["signed_in"], False)

    def test_a_personal_question_carries_its_connection_notes(self):
        self.client.post(
            "/signup",
            json={"name": "Soron", "email": "soron@pu.edu.bd", "password": "hunter2hunter2"},
        )
        response = self.client.post("/ask", json={"question": "What is my attendance?"})
        self.assertEqual(response.status_code, 200, response.text[:200])
        body = response.json()
        self.assertIn("personal_notes", body)
        self.assertTrue(
            any("SIMS is not connected" in note for note in body["personal_notes"]),
            str(body["personal_notes"]),
        )

    def test_a_university_question_carries_no_personal_notes(self):
        self.client.post(
            "/signup",
            json={"name": "Soron", "email": "soron@pu.edu.bd", "password": "hunter2hunter2"},
        )
        response = self.client.post(
            "/ask", json={"question": "What is the attendance policy?"}
        )
        body = response.json()
        self.assertEqual(body["personal_notes"], [])
        self.assertFalse(body["personal"])

    def test_the_personal_summary_needs_a_signed_in_student(self):
        self.assertEqual(self.client.get("/personal/summary").status_code, 401)
        self.client.post(
            "/signup",
            json={"name": "Soron", "email": "soron@pu.edu.bd", "password": "hunter2hunter2"},
        )
        self.assertEqual(self.client.get("/personal/summary").status_code, 200)

    def test_the_quick_links_do_not_need_a_signed_in_student(self):
        # The interface asks for them on every page load.  A 401 on
        # every signed-out page would be a console error on every
        # signed-out page, and people learn to ignore the console.
        response = self.client.get("/personal/links")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["meet"].startswith("https://"))


class TestWhatsApp(unittest.TestCase):
    """The share door, which needs no configuration at all."""

    def test_the_share_link_carries_the_text(self):
        url = share_to_whatsapp("Your attendance is 87 percent.")
        self.assertTrue(url.startswith("https://wa.me/"))
        self.assertIn("attendance", url)

    def test_a_phone_number_opens_that_chat(self):
        url = share_to_whatsapp("hello", phone="+880 1711-000000")
        self.assertTrue(url.startswith("https://wa.me/8801711000000"))

    def test_the_webhook_handshake_checks_the_token(self):
        ok = whatsapp_api.CloudApi.verify_webhook(
            "subscribe", "mytoken", "12345", "mytoken"
        )
        self.assertEqual(ok, "12345")
        with self.assertRaises(whatsapp_api.WhatsAppError):
            whatsapp_api.CloudApi.verify_webhook("subscribe", "wrong", "12345", "mytoken")

    def test_incoming_messages_are_parsed(self):
        payload = {
            "entry": [
                {
                    "changes": [
                        {
                            "value": {
                                "messages": [
                                    {"from": "8801711", "text": {"body": "hi"}, "timestamp": "1"}
                                ]
                            }
                        }
                    ]
                }
            ]
        }
        messages = whatsapp_api.CloudApi.parse_incoming(payload)
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0]["text"], "hi")


if __name__ == "__main__":
    unittest.main()
