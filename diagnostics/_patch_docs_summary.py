"""The panel shows the reading the answer was built from.

A password session cannot renew itself over plain HTTP -- there is no
way to answer Google's password prompt without a browser.  The panel's
record drawer used to read Google over plain HTTP, so as soon as the
session had gone old it said *"the session may have ended -- sign in
again"*, while the answer, read a moment later in a browser, worked and
had renewed the session by itself.

So the panel shows the record the answering path keeps.  These are the
checks that it does not go back to making a reading of its own.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")

TEST_EDITS: list[tuple[str, str]] = [
    (
        '''class TestOnlyTheStudentCanTakeItApart(unittest.TestCase):''',
        '''class TestThePanelShowsTheAnsweringPathsReading(unittest.TestCase):
    """The panel and the answer must not make readings of their own.

    A password session cannot renew itself over plain HTTP, so a plain
    reading of one fails as soon as the session has gone old -- and the
    panel used to make exactly that reading, and so told the student to
    sign in again while the answer worked.
    """

    def setUp(self):
        self.source = (ROOT / "campus_pu" / "api" / "accounts.py").read_bytes().decode("utf-8")

    def test_the_summary_does_not_read_google_over_plain_http(self):
        self.assertNotIn("google_session_api.classroom_courses(session)", self.source)
        self.assertNotIn("google_session_api.calendar_events(session)", self.source)

    def test_the_summary_shows_the_record_the_answering_path_keeps(self):
        self.assertIn('get_record(user, "classroom")', self.source)
        self.assertIn('get_record(user, "calendar")', self.source)

    def test_it_says_so_when_there_is_no_reading_yet(self):
        self.assertIn("Google Classroom is connected but has not been read yet", self.source)


class TestOnlyTheStudentCanTakeItApart(unittest.TestCase):''',
    ),
]

README_EDITS: list[tuple[str, str]] = [
    (
        """**The panel and the answer say the same thing.** They used to ask
different questions -- the panel asked whether there was a connector
record, and the answer asked whether there was a session that worked --
so the panel could say CONNECTED while the answer said *"Google Classroom
is not connected for this account"*. Both now ask the same question, in
one place, and give the same answer.
""",
        """**The panel and the answer say the same thing.** They used to ask
different questions -- the panel asked whether there was a connector
record, and the answer asked whether there was a session that worked --
so the panel could say CONNECTED while the answer said *"Google Classroom
is not connected for this account"*. Both now ask the same question, in
one place, and give the same answer. The record drawer shows **the
reading the answer was built from**, rather than making a reading of its
own: a plain HTTP reading cannot renew a session that has gone old, so
it used to tell the student to sign in again while the answer, read a
moment later in a browser, worked.
""",
    ),
]

AGENTS_EDITS: list[tuple[str, str]] = [
    (
        """123. **No arm reaches out of the carried pose.** An arm held out to the
    side, with a paw on the end of it, reads as grabbing -- and a cat
    that is being held keeps her paws close to her. The student asked
    for that arm to be taken away, so it is not to be put back by a
    later hand that is only trying to help.
""",
        """123. **No arm reaches out of the carried pose.** An arm held out to the
    side, with a paw on the end of it, reads as grabbing -- and a cat
    that is being held keeps her paws close to her. The student asked
    for that arm to be taken away, so it is not to be put back by a
    later hand that is only trying to help.
124. **The panel shows the reading the answer was built from.** A
    password session cannot renew itself over plain HTTP -- there is no
    way to answer Google's password prompt without a browser -- so a
    panel that makes a reading of its own says "sign in again" as soon
    as the session has gone old, while the answer, read in a browser,
    works. The record drawer shows the record the answering path keeps.
""",
    ),
]


def patch(path: pathlib.Path, edits: list[tuple[str, str]], marker: str) -> bool:
    """Apply the edits to one file, keeping the endings it already had."""
    raw = path.read_bytes()
    crlf = raw.count(b"\r\n") > raw.count(b"\n") / 2
    text = raw.decode("utf-8").replace("\r\n", "\n")
    if marker in text:
        print(f"{path.name}: already patched")
        return False
    for old, new in edits:
        if old not in text:
            print(f"{path.name}: NOT FOUND -- {old.splitlines()[0][:70]}")
            return False
        text = text.replace(old, new, 1)
    out = text.replace("\n", "\r\n") if crlf else text
    path.write_bytes(out.encode("utf-8"))
    print(f"{path.name}: patched ({len(edits)} edits)")
    return True


def main() -> int:
    ok = True
    ok &= patch(
        ROOT / "tests" / "test_google_stays.py",
        TEST_EDITS,
        "class TestThePanelShowsTheAnsweringPathsReading",
    )
    ok &= patch(ROOT / "README.md", README_EDITS, "the reading the answer was built from")
    ok &= patch(ROOT / "AGENTS.md", AGENTS_EDITS, "124. **The panel shows the reading")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
