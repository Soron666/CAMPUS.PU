"""The service stops when its window does, and any Google key is accepted.

Two things a student notices on the first day:

* the server must not outlive the command window that started it -- a
  leftover process keeps the port and the next launch looks broken;
* the key pasted into the page must work, whatever shape Google issued
  it in.  Google issues both ``AIza...`` and ``AQ....`` keys, and a
  retired model must not cost the student their answer.
"""

from __future__ import annotations

import json
import os
import re
import signal
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from campus_pu import llm_settings
from campus_pu.config import Settings
from campus_pu.llm.http_providers import (
    DEFAULT_GEMINI_MODEL,
    GEMINI_MODEL_FALLBACKS,
    GeminiProvider,
    _model_refused,
    resolve_gemini_model,
)
from campus_pu.lifecycle import (
    Service,
    clear_pid,
    describe_platform,
    pid_path,
    process_alive,
    running_pid,
    stop_service,
    write_pid,
)


def _settings_in(tmp: str) -> Settings:
    root = Path(tmp)
    settings = Settings.from_env()
    settings.root = root
    settings.accounts_db = root / "data" / "accounts.db"
    settings.accounts_key = root / "data" / "master.key"
    settings.ensure_dirs()
    return settings


# ----------------------------------------------------------------------
# the service and its window
# ----------------------------------------------------------------------


class TestThePidFile(unittest.TestCase):
    def test_the_pid_is_written_and_removed(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = _settings_in(tmp)
            self.assertFalse(pid_path(settings).exists())
            write_pid(settings)
            self.assertTrue(pid_path(settings).exists())
            self.assertEqual(
                pid_path(settings).read_text(encoding="utf-8").strip(),
                str(os.getpid()),
            )
            clear_pid(settings)
            self.assertFalse(pid_path(settings).exists())

    def test_a_running_service_is_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = _settings_in(tmp)
            write_pid(settings)
            self.assertEqual(running_pid(settings), os.getpid())

    def test_a_pid_that_has_gone_is_not_a_running_service(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = _settings_in(tmp)
            pid_path(settings).parent.mkdir(parents=True, exist_ok=True)
            pid_path(settings).write_text("999999999", encoding="utf-8")
            self.assertEqual(running_pid(settings), 0)

    def test_a_file_that_is_not_a_pid_is_not_a_service(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = _settings_in(tmp)
            pid_path(settings).parent.mkdir(parents=True, exist_ok=True)
            pid_path(settings).write_text("not a pid", encoding="utf-8")
            self.assertEqual(running_pid(settings), 0)

    def test_the_process_of_this_test_is_alive(self):
        self.assertTrue(process_alive(os.getpid()))

    def test_a_process_that_is_not_there_is_not_alive(self):
        self.assertFalse(process_alive(999999999))


class TestTheService(unittest.TestCase):
    def test_installing_writes_the_pid_and_finishing_removes_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = _settings_in(tmp)
            service = Service(settings, lambda: None, watch_parent=False)
            service.install()
            self.assertTrue(pid_path(settings).exists())
            service.finish()
            self.assertFalse(pid_path(settings).exists())

    def test_ctrl_c_asks_the_service_to_stop(self):
        """Ctrl+C is the stop a student actually presses.

        The handler is called the way the interpreter calls it, rather
        than by raising the signal at this process: on Windows the
        signal is delivered while the thread is inside the call that
        raised it, and the handler that would answer it is the one the
        interpreter runs afterwards -- so the two deadlock.
        """

        with tempfile.TemporaryDirectory() as tmp:
            settings = _settings_in(tmp)
            asked = []
            service = Service(settings, lambda: asked.append(True), watch_parent=False)
            previous = signal.getsignal(signal.SIGINT)
            try:
                service.install()
                installed = signal.getsignal(signal.SIGINT)
                self.assertIsNot(installed, previous, "Ctrl+C was not taken over")
                installed(signal.SIGINT, None)
            finally:
                signal.signal(signal.SIGINT, previous)
                service.finish()
            self.assertTrue(asked, "the service was not asked to stop")

    def test_the_console_close_event_is_handled(self):
        """Closing the window is the stop a student actually performs.

        Windows sends CTRL_CLOSE_EVENT to everything attached to the
        console.  Python ignores it by default, so the handler is
        installed here -- and the test calls the handler the way the
        system does.
        """

        if os.name != "nt":
            self.skipTest("the console close event is a Windows thing")

        from campus_pu import lifecycle

        with tempfile.TemporaryDirectory() as tmp:
            settings = _settings_in(tmp)
            asked = []
            service = Service(settings, lambda: asked.append(True), watch_parent=False)
            before = len(lifecycle._CONSOLE_HANDLERS)
            service.install()
            try:
                self.assertGreater(
                    len(lifecycle._CONSOLE_HANDLERS),
                    before,
                    "the console close event was not taken over",
                )
                lifecycle._CONSOLE_HANDLERS[-1](2)  # CTRL_CLOSE_EVENT
            finally:
                service.finish()
            self.assertTrue(asked, "closing the window did not stop the service")

    def test_stopping_a_service_that_is_not_running_says_so(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = _settings_in(tmp)
            stopped, pid = stop_service(settings)
            self.assertFalse(stopped)
            self.assertEqual(pid, 0)

    def test_the_stop_command_reports_nothing_to_stop(self):
        from campus_pu.cli import cmd_stop

        with tempfile.TemporaryDirectory() as tmp:
            settings = _settings_in(tmp)
            args = mock.Mock()
            code = cmd_stop(args, settings)
        self.assertEqual(code, 0)

    def test_this_machine_says_how_it_stops_the_service(self):
        text = describe_platform()
        self.assertTrue(text)
        self.assertIn("console" if os.name == "nt" else "SIGINT", text)


class TestTheIndexKeepsUpWithTheCorpus(unittest.TestCase):
    """A document that was collected but never indexed cannot be cited."""

    def _settings_in(self, tmp: str) -> Settings:
        root = Path(tmp)
        settings = Settings.from_env()
        settings.root = root
        settings.corpus_dir = root / "corpus"
        settings.index_dir = root / "index"
        settings.accounts_db = root / "data" / "accounts.db"
        settings.accounts_key = root / "data" / "master.key"
        settings.ensure_dirs()
        return settings

    def _write_index(self, settings, built_at: str) -> None:
        settings.index_dir.mkdir(parents=True, exist_ok=True)
        (settings.index_dir / "manifest.json").write_text(
            json.dumps({"built_at": built_at}), encoding="utf-8"
        )

    def test_an_index_that_was_never_built_is_stale(self):
        from campus_pu.knowledge import index_is_stale

        with tempfile.TemporaryDirectory() as tmp:
            settings = self._settings_in(tmp)
            self.assertTrue(index_is_stale(settings))

    def test_a_document_newer_than_the_index_makes_it_stale(self):
        from campus_pu.knowledge import index_is_stale

        with tempfile.TemporaryDirectory() as tmp:
            settings = self._settings_in(tmp)
            self._write_index(settings, "2026-01-01T00:00:00+00:00")
            page = settings.corpus_dir / "web" / "notice.html"
            page.parent.mkdir(parents=True, exist_ok=True)
            page.write_text("<html><body>notice</body></html>", encoding="utf-8")
            self.assertTrue(index_is_stale(settings))

    def test_an_index_that_is_newer_than_the_corpus_is_fresh(self):
        from campus_pu.knowledge import index_is_stale

        with tempfile.TemporaryDirectory() as tmp:
            settings = self._settings_in(tmp)
            page = settings.corpus_dir / "web" / "notice.html"
            page.parent.mkdir(parents=True, exist_ok=True)
            page.write_text("<html><body>notice</body></html>", encoding="utf-8")
            self._write_index(settings, "2099-01-01T00:00:00+00:00")
            self.assertFalse(index_is_stale(settings))

    def test_the_sidecar_of_a_page_is_not_a_document(self):
        """A sidecar is written on every collection, so it must not make
        the index look stale every time."""

        from campus_pu.knowledge import index_is_stale

        with tempfile.TemporaryDirectory() as tmp:
            settings = self._settings_in(tmp)
            self._write_index(settings, "2026-01-01T00:00:00+00:00")
            sidecar = settings.corpus_dir / "web" / "notice.html.meta.json"
            sidecar.parent.mkdir(parents=True, exist_ok=True)
            sidecar.write_text("{}", encoding="utf-8")
            self.assertFalse(index_is_stale(settings))


class TestTheCoverageGate(unittest.TestCase):
    """A question the corpus answers must not be refused over a spelling."""

    def test_a_word_spelled_differently_still_counts_as_covered(self):
        from campus_pu.retrieval.hybrid import word_covered

        evidence = {"medical", "center", "emergency", "contact"}
        self.assertTrue(word_covered("centre", evidence))
        self.assertTrue(word_covered("emergenc", evidence))
        # The word itself is covered too -- that is the ordinary case,
        # and it is not a spelling variant.
        self.assertTrue(word_covered("emergency", evidence))

    def test_a_different_word_is_not_a_spelling(self):
        from campus_pu.retrieval.hybrid import word_covered

        evidence = {"medical", "center", "emergency", "contact"}
        self.assertFalse(word_covered("hostel", evidence))
        self.assertFalse(word_covered("fees", evidence))
        # A short word is not allowed to match loosely: "lab" is not
        # "label", and it is only three letters.
        self.assertFalse(word_covered("lab", {"label"}))

    def test_a_question_about_a_spelled_word_is_not_refused(self):
        """The medical centre question has to reach the model.

        The document says "Medical Center" and "Emergency Contact:
        01958-657249"; the student writes "medical centre" and asks for
        the "number".  Refusing that over the spelling would refuse an
        answer the corpus holds.
        """

        from campus_pu.retrieval.hybrid import coverage_ratio

        class Hit:
            class chunk:  # noqa: N801 - a stand-in, not a class to name
                title = "Medical Center"
                section = ""
                authority = "official"
                text = (
                    "Remarks: This schedule may change every month and in any "
                    "special circumstances. Emergency Contact: 01958-657249"
                )

            score = 1.0
            lexical_score = 1.0
            dense_score = 1.0

        class NameHit:
            class chunk:  # noqa: N801
                title = "Medical Center"
                section = ""
                authority = "official"
                text = "Medical Center On-Campus Medical Center"

            score = 1.0
            lexical_score = 1.0
            dense_score = 1.0

        hits = [Hit(), NameHit()]
        ratio = coverage_ratio(
            ["emergency", "contact", "number", "medical", "centre"], hits
        )
        self.assertGreaterEqual(ratio, 0.65)

    def test_a_question_the_corpus_does_not_cover_is_still_refused(self):
        from campus_pu.retrieval.hybrid import coverage_ratio

        class Hit:
            class chunk:  # noqa: N801
                title = "Medical Center"
                section = ""
                authority = "official"
                text = "Emergency Contact: 01958-657249"

            score = 1.0
            lexical_score = 1.0
            dense_score = 1.0

        hits = [Hit() for _ in range(3)]
        ratio = coverage_ratio(
            ["hostel", "rent", "semester", "deposit"], hits
        )
        self.assertLess(ratio, 0.65)


# ----------------------------------------------------------------------
# the key
# ----------------------------------------------------------------------


class TestTheKey(unittest.TestCase):
    def test_a_byte_order_mark_is_removed(self):
        """A key pasted out of a Windows editor carries an invisible mark."""

        self.assertEqual(
            llm_settings.normalize_key("\ufeffAIzaSyTESTKEY"),
            "AIzaSyTESTKEY",
        )

    def test_a_newline_and_spaces_are_removed(self):
        self.assertEqual(
            llm_settings.normalize_key("  AQ.TESTKEY  \n"),
            "AQ.TESTKEY",
        )

    def test_both_shapes_of_key_are_recognised(self):
        self.assertEqual(llm_settings.key_kind("AIzaSyABCDEFGHIJKLMNOP"), "AIza")
        self.assertEqual(llm_settings.key_kind("AQ.TESTKEY"), "AQ")
        self.assertEqual(llm_settings.key_kind("something else"), "unknown")

    def test_a_saved_key_is_kept_encrypted_and_reads_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = _settings_in(tmp)
            key = "AQ.TESTKEY"
            llm_settings.save_key(settings, "\ufeff" + key + "\n")
            self.assertEqual(llm_settings.saved_key(settings), key)
            raw = pid_path(settings).parent.joinpath("llm.json").read_text(encoding="utf-8")
            self.assertNotIn(key, raw, "the key was written in the clear")

    def test_an_empty_key_is_refused_rather_than_stored(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = _settings_in(tmp)
            with self.assertRaises(ValueError):
                llm_settings.save_key(settings, "   ")

    def test_the_status_does_not_echo_the_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = _settings_in(tmp)
            llm_settings.save_key(settings, "AQ.TESTKEY")
            status = llm_settings.status(settings)
            self.assertNotIn("AQ.TESTKEY", json.dumps(status))


# ----------------------------------------------------------------------
# the model
# ----------------------------------------------------------------------


class TestTheModel(unittest.TestCase):
    def test_the_default_model_is_one_the_key_can_reach(self):
        """The default has to be a model a free key may actually use."""

        self.assertIn(DEFAULT_GEMINI_MODEL, GEMINI_MODEL_FALLBACKS)

    def test_google_own_model_names_are_understood(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("CAMPUS_PU_GEMINI_MODEL", None)
            self.assertEqual(
                resolve_gemini_model("models/gemini-3.1-pro-preview"),
                "gemini-3.1-pro-preview",
            )

    def test_a_retired_model_is_not_the_only_thing_that_is_tried(self):
        """A 404 on the first model must not cost the student the answer."""

        self.assertGreater(len(GEMINI_MODEL_FALLBACKS), 1)

    def test_a_refused_model_is_told_apart_from_a_refused_request(self):
        self.assertTrue(_model_refused("HTTP 404: no longer available"))
        self.assertTrue(_model_refused("HTTP 429: quota"))
        self.assertTrue(_model_refused("HTTP 503: high demand"))
        self.assertFalse(_model_refused("HTTP 400: invalid argument"))
        self.assertFalse(_model_refused("TimeoutError: timed out"))

    def test_a_retired_model_falls_back_to_one_that_answers(self):
        """The whole point: the answer arrives, from the next model."""

        calls: list[str] = []

        class Resp:
            def __init__(self, payload):
                self.payload = payload

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return json.dumps(self.payload).encode("utf-8")

        def urlopen(request, timeout=None):
            url = request.full_url
            model = url.split("/models/")[1].split(":")[0]
            calls.append(model)
            if model == "gemini-2.5-flash":
                raise _http_error(404, "This model is no longer available to new users.")
            return Resp(
                {"candidates": [{"content": {"parts": [{"text": "ok"}]}}]}
            )

        provider = GeminiProvider(model="gemini-2.5-flash", api_key="AQ.key")
        with mock.patch("urllib.request.urlopen", side_effect=urlopen):
            result = provider.generate("hi")
        self.assertTrue(result.ok, result.error)
        self.assertEqual(result.text, "ok")
        self.assertIn("gemini-2.5-flash", calls)
        self.assertGreater(len(calls), 1)

    def test_a_bad_request_is_not_retried_against_other_models(self):
        calls: list[str] = []

        def urlopen(request, timeout=None):
            calls.append(request.full_url)
            raise _http_error(400, "Invalid argument.")

        provider = GeminiProvider(model="gemini-2.5-flash", api_key="AQ.key")
        with mock.patch("urllib.request.urlopen", side_effect=urlopen):
            result = provider.generate("hi")
        self.assertFalse(result.ok)
        # One attempt, plus the retry without the thinking field.
        self.assertLessEqual(len(calls), 2)

    def test_the_reason_reported_is_the_first_one_not_the_last(self):
        """A retired model at the end of the list must not be blamed.

        The chain ends with the models that only a paying key reaches.
        Reporting "this model is no longer available" when the real
        problem was a spent allowance would send the student looking in
        the wrong place.
        """

        def urlopen(request, timeout=None):
            model = request.full_url.split("/models/")[1].split(":")[0]
            if model == "gemini-flash-lite-latest":
                raise _http_error(429, "You exceeded your current quota.")
            raise _http_error(404, "This model is no longer available to new users.")

        provider = GeminiProvider(model="gemini-flash-lite-latest", api_key="AQ.key")
        with mock.patch("urllib.request.urlopen", side_effect=urlopen):
            result = provider.generate("hi")
        self.assertFalse(result.ok)
        self.assertIn("429", result.error)
        self.assertNotIn("no longer available", result.error)

    def test_a_model_this_key_may_not_use_is_not_asked_again(self):
        calls: list[str] = []

        def urlopen(request, timeout=None):
            model = request.full_url.split("/models/")[1].split(":")[0]
            calls.append(model)
            if model == "gemini-2.5-flash":
                raise _http_error(404, "This model is no longer available to new users.")
            return _ok_response("ok")

        provider = GeminiProvider(model="gemini-2.5-flash", api_key="AQ.key")
        with mock.patch("urllib.request.urlopen", side_effect=urlopen):
            provider.generate("hi")
        self.assertIn("gemini-2.5-flash", calls)
        # The second question must not pay for the retired model again.
        calls.clear()
        with mock.patch("urllib.request.urlopen", side_effect=urlopen):
            provider.generate("hi")
        self.assertNotIn("gemini-2.5-flash", calls)


class _Resp:
    """A stand-in for what urllib hands back."""

    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


def _ok_response(text="ok"):
    return _Resp({"candidates": [{"content": {"parts": [{"text": text}]}}]})


def _http_error(code: int, message: str):
    import io
    import urllib.error

    body = json.dumps({"error": {"message": message}}).encode("utf-8")
    return urllib.error.HTTPError(
        "https://example.invalid", code, message, {}, io.BytesIO(body)
    )


class TestTheTreeHoldsNoKey(unittest.TestCase):
    """A key that is written down in a test is a key in the world.

    A Gemini key was pasted into a test while the key handling was being
    written, and it stayed there.  GitHub's push protection caught it on
    the way to the repository, which is the last place it should have
    been caught: the key belongs to the student, and it was in a file
    that anybody with the project can read.

    So the tree is checked for keys, and a key-shaped string in any file
    is a failure.  The pattern is written in pieces, so that this test
    does not hold a key-shaped string itself.
    """

    #: A Google key is a prefix and then a long run of key characters.
    PATTERN = re.compile(
        "A" + "Q" + r"\.[A-Za-z0-9_-]{25,}|" + "AI" + "za[A-Za-z0-9_-]{30,}"
    )

    def test_no_file_in_the_tree_holds_a_key(self):
        root = Path(__file__).resolve().parent.parent
        skip_suffixes = {".png", ".jpg", ".jpeg", ".gif", ".pdf", ".npy", ".zip"}
        skip_parts = {"node_modules", ".git", ".venv", "__pycache__"}
        found: list[str] = []
        for path in root.rglob("*"):
            if not path.is_file():
                continue
            if skip_parts.intersection(path.parts):
                continue
            if path.suffix.lower() in skip_suffixes:
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if self.PATTERN.search(text):
                found.append(str(path.relative_to(root)))
        self.assertEqual(found, [], "a key is written down in " + ", ".join(found))
