"""The diagnostics folder holds tools, and the one-offs are in the log.

There were over six hundred files in ``diagnostics/`` once, and most of
them were scripts that did **one** job: patch this file, update that
report, print this measurement once.  They were the history of the work,
and the history is in the git log -- so the one-offs were *moved* out of
the tree and the git log kept them.

That is a decision that decays quietly.  Nothing stops a folder from
filling up again, one round at a time, and nothing stops a script that
does one job from looking like a tool because it sits next to a hundred
others that do one job.  So the rule is pinned here:

* what stays is what can be run again and means something on its own --
  a tool whose name says what it looks at, a script that looks at a
  running service, or something another file refers to;
* everything named in the notes and the readme exists, so a pointer is
  never a dead end;
* the moved files are still in the git log, because that is where the
  history lives;
* and the page is spliced, not rewritten -- by one standing tool, not
  by a new one-off script each time.
"""

from __future__ import annotations

import importlib.util
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIAGNOSTICS = ROOT / "diagnostics"


def _load(name: str):
    """Load a module out of ``diagnostics/`` by its file name."""

    path = DIAGNOSTICS / ("%s.py" % name)
    spec = importlib.util.spec_from_file_location("diagnostics_%s" % name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class TestTheFolderHoldsWhatCanBeRunAgain(unittest.TestCase):
    """A script stays when it can be run again and means something on its own."""

    def setUp(self) -> None:
        self.archiver = _load("archive_the_one_off_scripts")

    def test_the_archiver_and_the_splice_tool_are_here(self):
        """The two tools that keep the folder honest are in it."""

        self.assertTrue((DIAGNOSTICS / "archive_the_one_off_scripts.py").is_file())
        self.assertTrue((DIAGNOSTICS / "splice.py").is_file())

    def test_the_folder_says_what_it_holds(self):
        """A reader who opens the folder can tell what it is for."""

        readme = DIAGNOSTICS / "README.md"
        self.assertTrue(readme.is_file(), "diagnostics/ has no README.md")
        text = readme.read_text(encoding="utf-8")

        self.assertIn("What stays", text)
        self.assertIn("git log", text)
        self.assertIn("archive_the_one_off_scripts.py", text)

    def test_no_one_off_script_is_left_in_the_folder(self):
        """The archiving is finished, and it stays finished.

        This is the rule that decays: every round adds a script or two,
        and one day the folder is a junk drawer again.  The check is the
        archiver's own rule -- the same one it used to do the archiving
        -- so there is one source of truth.
        """

        keep, move = self.archiver.classify()
        self.assertEqual(
            [path.name for path in move],
            [],
            "these scripts did one job and should be moved out of the tree: "
            + ", ".join(path.name for path in move),
        )

    def test_the_folder_is_small(self):
        """Six hundred files is a folder nobody can read.

        The number is not the rule -- the rule is what the archiver
        decides -- but a folder that grows past this has stopped being
        a set of tools.
        """

        scripts = list(DIAGNOSTICS.glob("*.py"))
        self.assertLess(
            len(scripts),
            150,
            "diagnostics/ holds %d scripts -- the one-offs are coming back" % len(scripts),
        )


class TestEveryPointerIsAlive(unittest.TestCase):
    """A file named in the notes has to be there."""

    def _named_files(self) -> list[str]:
        """The diagnostics scripts that the notes and the readme name."""

        named: set[str] = set()
        for place in (ROOT / "AGENTS.md", ROOT / "README.md"):
            text = place.read_text(encoding="utf-8")
            for name in re.findall(r"diagnostics/([A-Za-z0-9_.-]+\.py)", text):
                named.add(name)
        return sorted(named)

    def test_the_named_scripts_exist(self):
        """A pointer to a script that is gone is a dead end."""

        missing = [
            name
            for name in self._named_files()
            if not (DIAGNOSTICS / name).is_file()
        ]
        self.assertEqual(missing, [], "named but not there: " + ", ".join(missing))

    def test_the_named_scripts_are_the_ones_that_stay(self):
        """A named script is a tool, so the rule has to agree."""

        archiver = _load("archive_the_one_off_scripts")
        keep, move = archiver.classify()
        staying = {path.name for path in keep}
        for name in self._named_files():
            self.assertIn(
                name,
                staying,
                "%s is named in the notes but the rule would move it" % name,
            )


@unittest.skipUnless((ROOT / ".git").exists(), "not a git checkout")
class TestTheMovedFilesAreInTheLog(unittest.TestCase):
    """The history is in the git log, and it is still there.

    The history is not in the bundle: a bundle is a tree of files and
    not a checkout, so the two tests below are about the repository and
    not about the bundle.  They are skipped when there is no ``.git``
    beside them, the same way the guard on the student's uploads is.
    """

    def _git(self, *args: str) -> str:
        done = subprocess.run(
            ["git", *args],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        return done.stdout

    def test_the_git_log_has_the_commits_that_touched_the_folder(self):
        """Thirty commits touch ``diagnostics/``.  They are the history."""

        commits = self._git("log", "--oneline", "--", "diagnostics/").splitlines()
        self.assertGreater(
            len(commits),
            20,
            "the git log has almost nothing about diagnostics/ -- the "
            "history is not where it should be",
        )

    def test_a_moved_script_is_still_in_the_git_log(self):
        """A moved file is not a lost file.

        ``_splice_pupa.py`` was one of the fifty-one scripts that did
        one splice.  It is not in the tree any more, and it is still in
        the log -- which is the whole point of moving it rather than
        deleting it.
        """

        found = self._git(
            "log",
            "--diff-filter=A",
            "--name-only",
            "--",
            "diagnostics/_splice_pupa.py",
        )
        self.assertIn(
            "_splice_pupa.py",
            found,
            "the moved script is not in the git log -- it was lost, not moved",
        )


class TestThePageIsSpliced(unittest.TestCase):
    """One standing tool, not a new one-off script each time."""

    def setUp(self) -> None:
        self.splice = _load("splice")
        self.folder = tempfile.TemporaryDirectory(prefix="campus-pu-splice-")
        self.addCleanup(self.folder.cleanup)

    def _write(self, text: str, bom: bool = False, crlf: bool = False) -> Path:
        path = Path(self.folder.name) / "app.js"
        data = text.replace("\n", "\r\n").encode("utf-8") if crlf else text.encode("utf-8")
        if bom:
            data = b"\xef\xbb\xbf" + data
        path.write_bytes(data)
        return path

    def test_a_splice_keeps_the_line_endings_and_the_mark(self):
        """The web files are CRLF and have to stay CRLF.

        A splice that rewrote the endings would show the whole file as
        changed, and the change would be invisible in the diff.
        """

        path = self._write("var a = 1;\nvar b = 2;\n", bom=True, crlf=True)
        text, bom, crlf = self.splice.read(path)
        self.assertTrue(bom)
        self.assertTrue(crlf)

        self.splice.write(path, text.replace("var a = 1;", "var a = 9;"), bom, crlf)
        raw = path.read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        self.assertIn(b"var a = 9;\r\n", raw)
        self.assertNotIn(b"\n\n", raw)

    def test_a_splice_that_cannot_find_its_anchor_stops(self):
        """A file that has moved is an error, not a silent double-insert."""

        path = self._write("var a = 1;\n")
        with self.assertRaises(SystemExit):
            self.splice.patch(path, "not in the file at all", "something else")
        self.assertEqual(path.read_text(encoding="utf-8"), "var a = 1;\n")

    def test_a_splice_is_idempotent(self):
        """Running it twice changes nothing the second time."""

        path = self._write("var a = 1;\nvar b = 2;\n")
        changed = self.splice.patch(
            path,
            "var a = 1;",
            "var a = 9;",
            marker="var a = 9;",
        )
        self.assertTrue(changed)
        self.assertEqual(path.read_text(encoding="utf-8"), "var a = 9;\nvar b = 2;\n")

        again = self.splice.patch(
            path,
            "var a = 1;",
            "var a = 9;",
            marker="var a = 9;",
        )
        self.assertFalse(again, "the second run changed the file again")
        self.assertEqual(path.read_text(encoding="utf-8"), "var a = 9;\nvar b = 2;\n")

    def test_the_backslash_is_built_and_not_written(self):
        """Every backslash in a splice is built with ``chr(92)``.

        The tool that writes the file turns a pair of backslashes into
        one, so a backslash that is written out by hand is a backslash
        that is quietly lost.  The tool therefore *builds* it, and hands
        it out as ``B``.
        """

        self.assertEqual(self.splice.B, chr(92))
        self.assertEqual(len(self.splice.B), 1)

    def test_a_splice_can_put_a_backslash_into_a_file(self):
        """The built backslash arrives as a backslash.

        This is the case the rule is about: a splice that puts a
        regular expression into the page, where the backslash has to
        survive the writing.
        """

        path = self._write("var a = 1;\n")
        escape = self.splice.B + "n"
        self.splice.patch(path, "var a = 1;", 'var a = "%s";' % escape)
        self.assertIn(self.splice.B + "n", path.read_text(encoding="utf-8"))

    def test_the_notes_still_say_the_backslash_rule(self):
        """The rule is in the notes, so it is still said."""

        notes = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("chr(92)", notes)


if __name__ == "__main__":
    unittest.main()
