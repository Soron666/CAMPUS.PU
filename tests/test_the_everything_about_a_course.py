"""Everything about one course.

The student typed *"give me everything about cse401"* and the answer was
*"I could not find that in the Presidency University documents I have"*.

The course was in their own record the whole time.  The classroom had
the work in it, the register had the title, the section, the credit and
the faculty, the exam schedule had the exam, a group had said
something about it, and a marks sheet had arrived on their phone.  The
answer could not be found because **nothing told the assistant which
course the line was about** -- the line went to the model, and the model
looked in the university's own documents.

So there is a command for it, and the command is asked **about**
something: the line the student typed is handed to it, and the course
is read out of that line, in the ways a student writes one.

Run:
    python run_tests.py
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from campus_pu import commands

WEB = Path(__file__).resolve().parents[1] / "campus_pu" / "api" / "web"


def a_record() -> commands.Records:
    """A record shaped the way the service shapes it."""

    records = commands.Records()
    records.courses = [
        {
            "id": "abc123",
            "name": "CSE401-19 Software Engineering",
            "section": "19",
            "teacher": "sumayiar",
            "assignments": [
                {
                    "title": "Lab Assignment 3",
                    "due": "2026-12-12T00:00:00Z",
                    "state": "CREATED",
                    "link": "https://classroom.google.com/a/x",
                },
                {
                    "title": "Quiz 1",
                    "due": "2026-12-05T00:00:00Z",
                    "state": "TURNED_IN",
                    "link": "",
                },
            ],
            "error": "",
        }
    ]
    records.registered = [
        {
            "code": "CSE401",
            "section": "19",
            "term": "Fall-26",
            "title": "Software Engineering",
            "credit": "3.00",
            "faculty": "sumayiar",
        }
    ]
    records.schedule = [
        {
            "code": "CSE401",
            "section": "19",
            "day": "Sunday",
            "start": "20:35:00",
            "end": "22:05:00",
            "room": "",
            "campus": "",
        }
    ]
    records.results = [
        {
            "code": "CSE107",
            "section": "15",
            "term": "Spring-24",
            "title": "Introduction to Computer Science",
            "grade": "A",
        }
    ]
    records.exams = [
        {
            "code": "CSE401",
            "section": "19",
            "date": "18 Dec, 26",
            "start": "10:30 am",
            "end": "12:30 pm",
            "room": "324",
            "campus": "Gulshan",
            "faculty": "sumayiar",
        }
    ]
    records.messages = [
        {
            "id": "1",
            "from": "a teacher",
            "group": "CSE401-19",
            "text": "The CSE401 assignment is posted.",
            "timestamp": "04 Dec, 18:54",
            "kind": "live",
        }
    ]
    records.media = [
        {"name": "CSE401 marks sheet.pdf", "kind": "pdf", "size": 35374, "text": "..."}
    ]
    return records


class TestTheCourseIsReadOutOfTheLine(unittest.TestCase):
    """The course is written in many ways, and all of them are read."""

    def test_the_course_in_the_usual_spelling(self):
        self.assertEqual(commands.the_course_in("give me everything about cse401"), "CSE401")

    def test_the_course_with_a_space(self):
        self.assertEqual(commands.the_course_in("everything about cse 401"), "CSE401")

    def test_the_course_with_a_dash(self):
        self.assertEqual(commands.the_course_in("everything about CSE-401"), "CSE401")

    def test_the_course_with_its_section(self):
        """The section is kept: "CSE403" and "CSE403-17" are two runs of
        the same course, and a student who names the section means
        that one."""

        self.assertEqual(commands.the_course_in("everything about CSE403-17"), "CSE403-17")

    def test_a_line_with_no_course_in_it(self):
        self.assertEqual(commands.the_course_in("everything about"), "")
        self.assertEqual(commands.the_course_in("give me everything about the semester"), "")

    def test_a_number_on_its_own_is_not_a_course(self):
        self.assertEqual(commands.the_course_in("everything about 401"), "")

    def test_a_word_and_a_number_is_not_a_course(self):
        """"the 401 room" is a room and not a course."""

        self.assertEqual(commands.the_course_in("everything about the 401 room"), "")

    def test_a_course_is_three_letters_and_three_digits(self):
        """That is how the university writes one: CSE, MAT, PHY, EEE."""

        self.assertEqual(commands.the_course_in("everything about CSE401"), "CSE401")
        self.assertEqual(commands.the_course_in("everything about MAT121"), "MAT121")

    def test_the_course_in_a_course_name(self):
        self.assertEqual(
            commands.the_course_in("CSE401-19 Software Engineering"), "CSE401-19"
        )


class TestTheLineIsACommand(unittest.TestCase):
    """A line with a course in it is the command."""

    def _the_command(self, text: str):
        found = commands.match(text)
        self.assertIsNotNone(found, "%r did not match any command" % text)
        return found

    def test_the_line_the_student_typed(self):
        self.assertEqual(
            self._the_command("give me everything about cse401").name, "everything"
        )

    def test_the_similar_lines(self):
        """The student will not say it the same way every time."""

        for text in [
            "tell me everything about cse401",
            "show me everything about CSE401",
            "everything about cse 401",
            "everything on cse401",
            "all about cse401",
            "tell me all about cse401",
            "what do i have for cse401",
            "give me everything about cse401 please",
        ]:
            self.assertEqual(
                self._the_command(text).name, "everything", "%r was not the command" % text
            )

    def test_a_line_with_a_subject_of_its_own_is_a_question(self):
        """"my assignments for CSE401" is a question, and it goes to the
        assistant -- it is not the command that gathers everything."""

        found = commands.match("my assignments for CSE401")
        if found is not None:
            self.assertNotEqual(found.name, "everything")

    def test_everything_about_the_assignments_is_not_the_course_command(self):
        """The line names no course, so it is not the course command."""

        found = commands.match("everything about my assignments")
        if found is not None:
            self.assertNotEqual(found.name, "everything")

    def test_the_command_is_told_that_it_takes_a_subject(self):
        command = commands.BY_NAME["everything"]
        self.assertTrue(command.takes_subject)
        self.assertFalse(commands.BY_NAME["assignments"].takes_subject)

    def test_the_catalogue_says_so(self):
        """The page needs to know, because the page decides whether a
        line is a command before it is sent anywhere."""

        catalogue = {one["name"]: one for one in commands.catalogue()}
        self.assertIn("everything", catalogue)
        self.assertTrue(catalogue["everything"]["takes_subject"])
        self.assertFalse(catalogue["assignments"]["takes_subject"])


class TestTheAnswerHoldsEverything(unittest.TestCase):
    """What the student asked for is in the answer."""

    def setUp(self):
        self.records = a_record()
        self.result = commands.BY_NAME["everything"].run(
            self.records, "give me everything about cse401"
        )

    def test_the_answer_is_about_the_course_that_was_asked_for(self):
        self.assertIn("CSE401", self.result.title)

    def test_the_work_is_in_it(self):
        self.assertIn("Lab Assignment 3", self.result.text)
        self.assertIn("Quiz 1", self.result.text)

    def test_the_course_itself_is_in_it(self):
        self.assertIn("Software Engineering", self.result.text)
        self.assertIn("3.00 credits", self.result.text)

    def test_the_classes_are_in_it(self):
        self.assertIn("Sunday", self.result.text)

    def test_the_exam_is_in_it(self):
        self.assertIn("18 Dec 2026", self.result.text)
        self.assertIn("room 324", self.result.text)

    def test_the_message_is_in_it(self):
        self.assertIn("The CSE401 assignment is posted.", self.result.text)

    def test_the_file_is_in_it(self):
        self.assertIn("CSE401 marks sheet.pdf", self.result.text)

    def test_the_grade_of_another_course_is_not_in_it(self):
        """The answer is about one course and not about the rest."""

        self.assertNotIn("Introduction to Computer Science", self.result.text)


class TestTheAnswerSaysWhenThereIsNothing(unittest.TestCase):
    """An empty answer must say that it is empty."""

    def test_a_course_nothing_is_known_about(self):
        """A course the student does not have is answered plainly, and
        the courses they do have are named."""

        records = commands.Records()
        records.registered = a_record().registered
        result = commands.BY_NAME["everything"].run(records, "everything about CSE999")
        self.assertIn("CSE999", result.text)
        self.assertIn("not one of your courses", result.text)
        self.assertIn("CSE401", result.text)

    def test_a_line_with_no_course_asks_which_one(self):
        result = commands.BY_NAME["everything"].run(a_record(), "everything about")
        self.assertIn("Which course?", result.text)
        self.assertIn("CSE401", result.text)


class TestTheRegisterIsRead(unittest.TestCase):
    """The register is read in pieces, and the term is taken off."""

    def setUp(self):
        from campus_pu.accounts import AccountStore
        from campus_pu.personal import PersonalResolver

        folder = Path(tempfile.mkdtemp())
        self.store = AccountStore(folder / "accounts.db", master_key=folder / "master.key")
        self.user = self.store.create_user(
            name="Soron", email="one@pu.edu.bd", password="hunter2hunter2"
        )
        self.store.set_record(
            self.user,
            "sims",
            {
                "facts": [
                    {
                        "section": "courses",
                        "label": (
                            "No.: 1; Code: CSE401; Course Title: Software Engineering; "
                            "Section: 19; Credit: 3.00; Faculty: sumayiar; "
                            "Semester: Fall-26"
                        ),
                    },
                    {
                        "section": "schedule",
                        "label": (
                            "Course: CSE401; Section: 19; Day: Sunday; "
                            "Start: 20:35:00; End: 22:05:00; Semester: Fall-26"
                        ),
                    },
                    {
                        "section": "results",
                        "label": (
                            "Spring-24 -- Course: CSE107; "
                            "Title: Introduction to Computer Science; Section: 15; "
                            "Credit: 3.00; Grade: A"
                        ),
                    },
                    {
                        "section": "exam",
                        "label": (
                            "Course: CSE401; Section: 19; Day: Friday; "
                            "date: 18 Dec, 26; Start: 10:30 am; End: 12:30 pm; "
                            "Room: 324; Campus: Gulshan"
                        ),
                    },
                ]
            },
        )
        self.resolver = PersonalResolver(account_store=self.store, user=self.user)

    def tearDown(self):
        self.store.close()

    def test_the_registered_courses_are_read(self):
        rows = self.resolver._register_rows("courses")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["code"], "CSE401")
        self.assertEqual(rows[0]["section"], "19")
        self.assertEqual(rows[0]["title"], "Software Engineering")
        self.assertEqual(rows[0]["credit"], "3.00")
        self.assertEqual(rows[0]["faculty"], "sumayiar")

    def test_the_schedule_is_read(self):
        rows = self.resolver._register_rows("schedule")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["day"], "Sunday")
        self.assertEqual(rows[0]["start"], "20:35:00")

    def test_a_result_row_is_read_with_its_term(self):
        """The register writes the term in front of the row, and the term
        is part of the fact: a grade without the term it was got in is
        half a fact."""

        rows = self.resolver._result_rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["code"], "CSE107")
        self.assertEqual(rows[0]["term"], "Spring-24")
        self.assertEqual(rows[0]["grade"], "A")

    def test_the_exam_rows_are_read(self):
        rows = self.resolver._exam_rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["code"], "CSE401")
        self.assertEqual(rows[0]["date"], "18 Dec, 26")


class TestTheLineIsHandedToTheCommand(unittest.TestCase):
    """The service and the page both have to know that this command is
    asked about something."""

    def test_the_service_hands_the_line_over(self):
        source = (
            Path(__file__).resolve().parents[1] / "campus_pu" / "api" / "app.py"
        ).read_text(encoding="utf-8")
        self.assertIn(
            'result = command.run(records, (payload.text or payload.question or "").strip())',
            source,
        )

    def test_the_service_only_matches_a_subject_command_when_a_course_is_named(self):
        source = (
            Path(__file__).resolve().parents[1] / "campus_pu" / "commands.py"
        ).read_text(encoding="utf-8")
        self.assertIn("if command.takes_subject and not the_course_in(lowered):", source)

    def test_the_page_knows_what_a_course_code_looks_like(self):
        js = (WEB / "app.js").read_text(encoding="utf-8")
        self.assertIn("function whatIsItAbout(text)", js)
        self.assertIn("if (!about.takes_subject) continue;", js)
        self.assertIn("if (!whatIsItAbout(lowered)) continue;", js)


class TestTheEndpointRunsIt(unittest.TestCase):
    """The line the student typed reaches the command, through the
    endpoint the page calls."""

    def setUp(self):
        try:
            from fastapi.testclient import TestClient
        except Exception:  # pragma: no cover - depends on the environment
            self.client = None
            return

        from campus_pu.config import Settings

        from campus_pu.api.app import create_app

        root = Path(tempfile.mkdtemp())
        settings = Settings.from_env(root=root)
        settings.accounts_db = root / "data" / "accounts.db"
        settings.accounts_key = root / "data" / "master.key"
        self.client = TestClient(create_app(settings), base_url="http://localhost")
        self.client.post(
            "/signup",
            json={
                "name": "A Student",
                "email": "241000009@student.presidency.edu.bd",
                "password": "a password of their own",
            },
        )

        # The record is the one the test holds, and not the one on the
        # machine: the test must not read anybody's real account.
        from campus_pu.personal import PersonalResolver

        self.original = PersonalResolver.command_records
        records = a_record()
        PersonalResolver.command_records = lambda self: records
        self.addCleanup(setattr, PersonalResolver, "command_records", self.original)

    def tearDown(self):
        if getattr(self, "client", None) is not None:
            self.client.close()

    def test_the_command_is_run_with_the_line_the_student_typed(self):
        if self.client is None:
            self.skipTest("the fastapi test client is not available")

        response = self.client.post(
            "/api/commands/run",
            json={"text": "give me everything about cse401", "session_id": "chat"},
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["matched"])
        self.assertEqual(body["command"], "everything")
        # The course came out of the line, so the answer is about it.
        self.assertIn("CSE401", body["title"])
        self.assertIn("Lab Assignment 3", body["text"])


if __name__ == "__main__":
    unittest.main()
