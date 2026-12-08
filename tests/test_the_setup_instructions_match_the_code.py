"""The setup instructions must say what the code does.

The code is Gemini-only: there is no local model runtime, nothing to
pull, and the answers are written by Google.  The files that tell a
student how to install it said that everything runs locally, that
there is no API key and no cloud service in the default path, and that
the whole system runs offline -- and the command that starts the
assistant called itself "a local, offline assistant".

A student who read those instructions would have installed it
expecting to work with the network off, and the page would have been
told that the local model was writing the answers.

So the drift is pinned here: the words that were wrong are not allowed
back, and the two things that are true are checked instead -- the
service listens on this machine only, and the versions are pinned.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class TestTheInstructionsSayWhatTheCodeDoes(unittest.TestCase):
    """The files that tell a student how to install it."""

    def setUp(self) -> None:
        self.requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8")
        self.agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        self.readme = (ROOT / "README.md").read_text(encoding="utf-8")

    def test_the_requirements_do_not_say_there_is_no_api_key(self):
        """The answers are written by Google.  That is the truth now."""

        self.assertNotIn("no API key", self.requirements)
        self.assertNotIn("no cloud service", self.requirements)

    def test_the_requirements_do_not_say_the_whole_system_runs_offline(self):
        """The index is built without a network.  The answers are not."""

        self.assertNotIn("the whole system runs offline", self.requirements)

    def test_the_requirements_say_where_the_answers_are_written(self):
        self.assertIn("Google Gemini", self.requirements)

    def test_the_notes_do_not_call_the_assistant_offline(self):
        """The first paragraph is what anybody reads first.

        The word "offline" is not the fault -- the offline extractive
        answerer is a real thing, and it is named in the paragraph on
        purpose.  What is not allowed is the assistant itself being
        described as offline.
        """

        opening = self.agents[: self.agents.find("## Running it")]
        self.assertNotIn("local, offline", opening)
        self.assertNotIn("offline assistant", opening)
        self.assertNotIn("offline, university", opening)

    def test_the_notes_say_where_the_answers_are_written(self):
        opening = self.agents[: self.agents.find("## Running it")]
        self.assertIn("Google Gemini", opening)

    def test_the_readme_does_not_say_the_local_model_writes_the_answers(self):
        self.assertNotIn("from the local model", self.readme)

    def test_the_command_does_not_call_itself_offline(self):
        from campus_pu.cli import build_parser

        parser = build_parser()
        self.assertNotIn("offline", parser.description)

    def test_the_lock_file_is_there(self):
        """A fresh install must not break on a new release."""

        self.assertTrue((ROOT / "requirements.lock").is_file())


class TestTheVersionsArePinned(unittest.TestCase):
    """``requirements.txt`` says what is needed; the lock says which."""

    def setUp(self) -> None:
        self.requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8")
        self.lock = (ROOT / "requirements.lock").read_text(encoding="utf-8")

    def _direct_dependencies(self) -> list[str]:
        names: list[str] = []
        for line in self.requirements.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            name = re.split(r"[<>=!~\[; ]", line, maxsplit=1)[0].strip()
            if name:
                names.append(name.lower().replace("_", "-"))
        return names

    def test_every_dependency_is_pinned_exactly(self):
        pinned = {}
        for line in self.lock.splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "==" not in line:
                continue
            name, _, version = line.partition("==")
            pinned[name.strip().lower().replace("_", "-")] = version.strip()

        missing: list[str] = []
        for name in self._direct_dependencies():
            if not pinned.get(name):
                missing.append(name)
        self.assertEqual(missing, [], "not pinned in requirements.lock: " + ", ".join(missing))

    def test_the_lock_pins_exactly_and_does_not_allow_a_range(self):
        for line in self.lock.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            self.assertIn("==", line, "the lock does not pin: " + line)
            self.assertNotIn(">=", line, "the lock allows a range: " + line)
            self.assertNotIn("<=", line, "the lock allows a range: " + line)


class TestTheServiceListensOnThisMachineOnly(unittest.TestCase):
    """The review asked for this to be confirmed, so it is pinned here.

    ``/knowledge/upload``, ``/corrections`` and ``PUT /settings/llm``
    ask for no sign-in, so anybody who can reach the service can use
    them.  That is fine on this machine -- nothing outside it can
    reach a service that listens on the loopback address -- and it is
    not fine on a LAN.
    """

    def _sub_commands(self):
        from campus_pu.cli import build_parser

        parser = build_parser()
        for action in parser._actions:
            choices = getattr(action, "choices", None)
            if isinstance(choices, dict) and "serve" in choices:
                return choices
        raise AssertionError("the parser has no commands")

    def test_both_commands_listen_on_the_loopback_address_by_default(self):
        commands = self._sub_commands()
        for command in ("serve", "web"):
            self.assertIn(command, commands)
            options = commands[command]
            host = [a for a in options._actions if a.dest == "host"]
            self.assertTrue(host, "the %s command has no --host" % command)
            self.assertEqual(
                host[0].default,
                "127.0.0.1",
                "%s does not listen on this machine only" % command,
            )

    def test_the_port_is_the_one_the_book_says(self):
        commands = self._sub_commands()
        for command in ("serve", "web"):
            options = commands[command]
            port = [a for a in options._actions if a.dest == "port"]
            self.assertTrue(port, "the %s command has no --port" % command)
            self.assertEqual(port[0].default, 8077)


if __name__ == "__main__":
    unittest.main()
