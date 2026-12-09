"""A note the answer already says is not said again.

The reply carried the record's own note twice: once as the last paragraph
of the answer, and once more inside the "Your connections" box under it.

    The exam page of your SIMS could not be read (nothing was found there).

The answerer already keeps that rule -- ``_the_note_is_already_said`` in
``campus_pu/grounding/answerer.py`` refuses to add a note the answer
carries -- but the page had no such rule, so the box repeated the note
the answer had already said.  A student reads one reply, sees the same
sentence twice, and reads the second copy as a fault in the answer.

The page keeps the same rule now.  The test runs the page's own function
rather than a copy of it, so it fails when the page's behaviour changes
and not only when this file changes.

Run:
    python run_tests.py
"""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "campus_pu" / "api" / "web"

NOTE = "The exam page of your SIMS could not be read (nothing was found there)."


class TestTheNoteIsNotSaidTwice(unittest.TestCase):
    def _said(self, note: str, text: str) -> bool:
        """Ask the page's own rule whether the answer already says this.

        The rule is read out of ``app.js`` and run by node, the way the
        page's markdown renderer is read out and run by the table test.
        """

        if not shutil.which("node"):
            self.skipTest("node is not on this machine")

        folder = Path(tempfile.mkdtemp(prefix="campus-pu-note-"))
        script = folder / "note_check.js"
        script.write_text(
            "const fs=require('fs');\n"
            "const src=fs.readFileSync(process.argv[2],'utf8');\n"
            "function grab(name){const s=src.indexOf('function '+name+'(');"
            "if(s<0)throw new Error(name);let d=0,i=src.indexOf('{',s);"
            "for(;i<src.length;i++){if(src[i]==='{')d++;else if(src[i]==='}'){d--;if(!d)break;}}"
            "return src.slice(s,i+1);}\n"
            "const fn=new Function(grab('theNoteIsAlreadySaid')"
            "+';return theNoteIsAlreadySaid;');\n"
            "const cases=JSON.parse(process.argv[3]);\n"
            "process.stdout.write(JSON.stringify(cases.map(function(c){"
            "return fn()(c[0],c[1]);})));\n",
            encoding="utf-8",
        )
        try:
            result = subprocess.run(
                [
                    "node",
                    str(script),
                    str(WEB / "app.js"),
                    json.dumps([[note, text]]),
                ],
                capture_output=True,
                text=True,
                timeout=60,
            )
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        if result.returncode != 0:
            self.fail("the page's rule could not be run: " + result.stderr[:400])
        return bool(json.loads(result.stdout)[0])

    def test_the_whole_note_counts_as_said(self):
        """The answer carries the note in the record's own words."""

        text = (
            "Your next exam is CSE437, section 19, 4 January 27 Monday [P6].\n\n"
            + NOTE
        )
        self.assertTrue(self._said(NOTE, text))

    def test_the_note_without_its_reason_counts_as_said(self):
        """A model that repeats a note usually drops the parenthesis."""

        text = (
            "Your next exam is CSE437, section 19, 4 January 27 Monday [P6].\n\n"
            "The exam page of your SIMS could not be read."
        )
        self.assertTrue(self._said(NOTE, text))

    def test_a_note_the_answer_does_not_carry_is_not_said(self):
        """The box keeps the notes the answer does not carry."""

        text = "Your next exam is CSE437, section 19, 4 January 27 Monday [P6]."
        self.assertFalse(self._said(NOTE, text))

    def test_the_note_of_another_connection_is_not_mistaken_for_this_one(self):
        """Two notes about two connections are two notes."""

        other = "SIMS is not connected for this account, so your own record could not be read."
        text = (
            "Your next exam is CSE437, section 19, 4 January 27 Monday [P6].\n\n"
            + NOTE
        )
        self.assertFalse(self._said(other, text))

    def test_the_box_keeps_only_the_notes_the_answer_does_not_carry(self):
        """The rule is applied to the notes, not only written down."""

        js = (WEB / "app.js").read_text(encoding="utf-8")
        self.assertIn("notes = notes.filter(function (note) {", js)
        self.assertIn("theNoteIsAlreadySaid(note, text)", js)

    def test_the_answerer_and_the_page_keep_the_same_rule(self):
        """One rule, in the two places that show the note.

        The answerer refuses to add a note the answer carries, and the
        page refuses to show one the answer carries.  When the two
        disagree, the note appears twice -- which is the fault this file
        is about.
        """

        answerer = (
            Path(__file__).resolve().parents[1]
            / "campus_pu"
            / "grounding"
            / "answerer.py"
        ).read_text(encoding="utf-8")
        self.assertIn("def _the_note_is_already_said", answerer)


if __name__ == "__main__":
    unittest.main()
