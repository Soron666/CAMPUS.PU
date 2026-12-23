"""The things the student can tell Megha to do.

The commands are the part of the assistant that does not think.  They
read the account's own connections and write the answer in code, which
is both faster and more exact than asking a language model to describe
a list of due dates.

What is tested here is the rule that decides which of the two a line of
text is, because getting that wrong is worse than either: a question
answered as a command is an answer nobody asked for.
"""

from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from campus_pu import commands
from campus_pu.commands import Records

try:
    from fastapi.testclient import TestClient

    HAS_CLIENT = True
except Exception:  # pragma: no cover - depends on the environment
    HAS_CLIENT = False


def _course(name="CSE401", assignments=None):
    return {
        "id": "c1",
        "name": name,
        "section": "A",
        "teacher": "Dr. Rahman",
        "assignments": list(assignments or []),
        "error": "",
    }


def _work(title="Assignment 1", due="2026-01-10", state="", submission=""):
    return {
        "title": title,
        "due": due,
        "state": state,
        "submission_state": submission,
        "link": "",
        "description": "",
    }


def _marked(title="Quiz 1", mark=18.0, maximum=20.0, submission="graded"):
    """An assignment that carries a mark and the maximum it is out of."""

    work = _work(title=title, submission=submission)
    work["score"] = mark
    work["max_points"] = maximum
    return work


class TestWhatCountsAsACommand(unittest.TestCase):
    def test_the_phrase_is_the_command(self):
        self.assertEqual(commands.match("what have i missed").name, "missing")
        self.assertEqual(commands.match("due this week").name, "due")
        self.assertEqual(commands.match("my next class").name, "classes")

    def test_the_name_of_the_assistant_is_dropped(self):
        """The student is addressing Megha, not asking something else."""

        self.assertEqual(commands.match("Megha, what have I missed?").name, "missing")
        self.assertEqual(commands.match("Puss, what have I missed?").name, "missing")
        self.assertEqual(commands.match("hey, next classes").name, "classes")

    def test_the_phrase_inside_the_line_is_still_the_command(self):
        self.assertEqual(commands.match("how much have i missed so far?").name, "missing")

    def test_a_question_is_not_a_command(self):
        """The most important rule: a question is asked, not done."""

        self.assertIsNone(commands.match("What is the tuition fee for the BSc in CSE programme?"))
        self.assertIsNone(commands.match("Who is the chairman of the department?"))
        self.assertIsNone(commands.match(""))

    def test_every_command_has_a_title_a_button_and_a_description(self):
        for command in commands.COMMANDS:
            self.assertTrue(command.title)
            self.assertTrue(command.button)
            self.assertTrue(command.description)
            self.assertTrue(command.phrases)


class TestTheMissingCommand(unittest.TestCase):
    def test_it_separates_what_is_late_from_what_is_still_to_do(self):
        records = Records(
            courses=[
                _course(
                    assignments=[
                        _work("Old lab", due="2020-01-01"),
                        _work("New essay", due="2099-01-01"),
                        _work("Handed in", due="2020-01-01", submission="turned in"),
                    ]
                )
            ]
        )
        result = commands.BY_NAME["missing"].run(records)
        self.assertIn("Past its due date", result.text)
        self.assertIn("Old lab", result.text)
        self.assertIn("Still to turn in", result.text)
        self.assertIn("New essay", result.text)
        self.assertNotIn("Handed in", result.text)

    def test_an_unread_group_is_worth_a_line(self):
        """A missed message is a missed thing, and the student asked for both."""

        records = Records(
            courses=[_course(assignments=[])],
            groups=[{"name": "CSE401", "unread": 3}],
        )
        result = commands.BY_NAME["missing"].run(records)
        self.assertIn("unread", result.text)

    def test_nothing_missed_says_so_plainly(self):
        records = Records(courses=[_course(assignments=[])])
        result = commands.BY_NAME["missing"].run(records)
        self.assertIn("Nothing is missing", result.text)


class TestTheOtherCommands(unittest.TestCase):
    def test_the_assignments_carry_their_state(self):
        records = Records(
            courses=[
                _course(
                    assignments=[
                        _work("Essay", due="2026-12-18", submission="turned in"),
                        _work("Lab", due="2026-12-20"),
                    ]
                )
            ]
        )
        result = commands.BY_NAME["assignments"].run(records)
        self.assertIn("Essay", result.text)
        self.assertIn("turned in", result.text)
        # A record that says nothing about the state is not a record that
        # says the student did nothing, so the work whose state is not
        # there is not called "not turned in".
        self.assertNotIn("not turned in", result.text)
        self.assertIn("the classroom does not say", result.text)

    def test_a_work_the_classroom_calls_not_turned_in_is_called_that(self):
        """The words are used when the classroom says them."""

        records = Records(
            courses=[
                _course(
                    assignments=[
                        _work("Essay", due="2026-12-18", submission="not turned in"),
                        _work("Lab", due="2026-12-20", submission="completed"),
                    ]
                )
            ]
        )
        result = commands.BY_NAME["assignments"].run(records)
        self.assertIn("not turned in", result.text)
        # "Completed Assignment" is what the Classwork list writes for
        # work the student has handed in.
        self.assertIn("shows it as completed", result.text)

    def test_the_classes_come_from_the_calendar(self):
        records = Records(
            events=[
                {
                    "title": "CSE401 Lecture",
                    "start": "2026-12-18T09:00:00Z",
                    "location": "Room 215",
                    "meet_link": "https://meet.google.com/abc",
                }
            ]
        )
        result = commands.BY_NAME["classes"].run(records)
        self.assertIn("CSE401 Lecture", result.text)
        self.assertIn("Room 215", result.text)
        self.assertEqual(result.source, "Google Calendar")

    def test_the_messages_carry_the_group_and_the_unread_count(self):
        records = Records(
            groups=[{"name": "CSE401 Batch", "unread": 2, "participants": 48}],
            messages=[
                {
                    "group": "CSE401 Batch",
                    "from": "Nazrul",
                    "text": "The exam schedule is out.",
                    "timestamp": "2026-12-01T10:00:00Z",
                }
            ],
        )
        result = commands.BY_NAME["messages"].run(records)
        self.assertIn("CSE401 Batch", result.text)
        self.assertIn("2 unread", result.text)
        self.assertIn("The exam schedule is out.", result.text)

    def test_a_source_that_could_not_be_read_is_said_so(self):
        """An empty list and an unread list are different answers."""

        records = Records(courses=[], unread_sources=["Google Classroom"])
        result = commands.BY_NAME["assignments"].run(records)
        self.assertIn("not connected", result.text)
        self.assertNotIn("There is no assignment in any of your classrooms", result.text)


class TestTheCgpaCommand(unittest.TestCase):
    """The CGPA is arithmetic over the student's own marks.

    Two things have to stay true of it: the number is weighted by the
    credit hours of the courses, and a course whose credits are unknown
    is named rather than quietly treated as a course with no credits.
    """

    def test_the_cgpa_is_weighted_by_the_credit_hours(self):
        records = Records(
            courses=[
                _course(
                    "CSE401 Software Engineering",
                    assignments=[_marked("Quiz 1", 18.0, 20.0)],
                ),
                _course(
                    "CSE402 Computer Architecture",
                    assignments=[_marked("Quiz 2", 15.0, 20.0)],
                ),
            ],
            credits={
                "CSE401 Software Engineering": 3.0,
                "CSE402 Computer Architecture": 1.0,
            },
        )
        result = commands.BY_NAME["cgpa"].run(records)
        # 90.00 and 75.00, weighted 3.00 and 1.00: (3 x 90 + 1 x 75) / 4
        self.assertIn("86.25", result.text)
        self.assertIn("CSE401 Software Engineering", result.text)
        self.assertIn("3.00 credits", result.text)
        self.assertIn("90.00", result.text)
        self.assertEqual(result.source, "Google Classroom")

    def test_a_course_with_no_known_credits_is_named(self):
        """A course whose credits are unknown is not a course with no credits."""

        records = Records(
            courses=[_course("CSE401", assignments=[_marked("Quiz 1", 18.0, 20.0)])],
            credits={"CSE402": 4.0},
        )
        result = commands.BY_NAME["cgpa"].run(records)
        self.assertIn("credits not known", result.text)
        self.assertIn("CSE401", result.text)

    def test_the_credit_distribution_may_be_keyed_by_the_course_code(self):
        """A classroom course is named after its code and its title."""

        records = Records(
            courses=[
                _course(
                    "CSE401 Software Engineering",
                    assignments=[_marked("Quiz 1", 18.0, 20.0)],
                )
            ],
            credits={"CSE401": 3.0},
        )
        result = commands.BY_NAME["cgpa"].run(records)
        self.assertIn("3.00 credits", result.text)
        self.assertNotIn("credits not known", result.text)

    def test_without_any_credits_it_is_an_unweighted_average(self):
        """A number that is not a CGPA has to say that it is not one."""

        records = Records(
            courses=[
                _course("CSE401", assignments=[_marked("Quiz 1", 18.0, 20.0)]),
                _course("CSE402", assignments=[_marked("Quiz 2", 10.0, 20.0)]),
            ],
        )
        result = commands.BY_NAME["cgpa"].run(records)
        self.assertIn("**not** a CGPA", result.text)
        self.assertIn("unweighted average", result.text)
        # 90.00 and 50.00: (90 + 50) / 2
        self.assertIn("70.00", result.text)

    def test_an_assignment_with_no_mark_is_skipped_and_counted(self):
        """Work that has not been graded yet is not a mark of zero."""

        records = Records(
            courses=[
                _course(
                    "CSE401",
                    assignments=[
                        _marked("Quiz 1", 18.0, 20.0),
                        _work("Quiz 2", submission="turned in"),
                    ],
                )
            ],
            credits={"CSE401": 3.0},
        )
        result = commands.BY_NAME["cgpa"].run(records)
        self.assertIn("90.00", result.text)
        self.assertIn("1 assignment(s) had no mark yet", result.text)

    def test_an_assignment_with_no_maximum_is_skipped_and_counted(self):
        records = Records(
            courses=[
                _course(
                    "CSE401",
                    assignments=[
                        _marked("Quiz 1", 18.0, 20.0),
                        _marked("Quiz 2", 5.0, 0.0),
                    ],
                )
            ],
            credits={"CSE401": 3.0},
        )
        result = commands.BY_NAME["cgpa"].run(records)
        self.assertIn("90.00", result.text)
        self.assertIn(
            "0 assignment(s) had no mark yet and 1 had no maximum marks",
            result.text,
        )

    def test_the_mark_is_read_under_the_name_the_connector_gives_it(self):
        """Google Classroom calls the mark the assigned grade."""

        work = _work("Quiz 1")
        work["assigned"] = 18.0
        work["max_points"] = 20.0
        records = Records(
            courses=[_course("CSE401", assignments=[work])],
            credits={"CSE401": 3.0},
        )
        result = commands.BY_NAME["cgpa"].run(records)
        self.assertIn("90.00", result.text)

    def test_no_grades_at_all_does_not_raise(self):
        """There is nothing to divide, and nothing is invented to divide."""

        records = Records(
            courses=[_course("CSE401", assignments=[_work("Quiz 1")])],
            credits={"CSE401": 3.0},
        )
        result = commands.BY_NAME["cgpa"].run(records)
        self.assertIn("No CGPA yet", result.text)
        self.assertIn("no marks yet", result.text)

    def test_an_empty_classroom_says_it_could_not_be_read(self):
        records = Records(courses=[], unread_sources=["Google Classroom"])
        result = commands.BY_NAME["cgpa"].run(records)
        self.assertIn("not connected", result.text)

    def test_the_phrases_find_the_command(self):
        self.assertEqual(commands.match("cgpa").name, "cgpa")
        self.assertEqual(commands.match("my cgpa").name, "cgpa")
        self.assertEqual(commands.match("calculate my cgpa").name, "cgpa")
        self.assertEqual(commands.match("what is my cgpa").name, "cgpa")
        self.assertEqual(commands.match("my grades").name, "cgpa")
        self.assertEqual(commands.match("gpa").name, "cgpa")


@unittest.skipUnless(HAS_CLIENT, "fastapi test client is not available")
class TestTheCommandEndpoints(unittest.TestCase):
    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.root = Path(self._tmp.name)
        from campus_pu.config import Settings

        self.settings = Settings.from_env(root=self.root)
        self.settings.embedding_backend = "hash"
        self.settings.llm_provider = "extractive"

        from campus_pu.api.app import create_app

        self.client = TestClient(create_app(self.settings), base_url="http://localhost")

    def tearDown(self):
        self._tmp.cleanup()

    def test_the_catalogue_lists_the_commands(self):
        response = self.client.get("/api/commands")
        self.assertEqual(response.status_code, 200)
        names = [command["name"] for command in response.json()["commands"]]
        self.assertIn("missing", names)
        self.assertIn("messages", names)

    def test_a_line_that_is_not_a_command_is_not_matched(self):
        response = self.client.post(
            "/api/commands/run",
            json={"text": "What is the tuition fee for the BSc in CSE programme?"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["matched"])

    def test_a_command_signed_out_asks_for_a_sign_in(self):
        response = self.client.post("/api/commands/run", json={"command": "missing"})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["matched"])
        self.assertTrue(data["signed_out"])
        self.assertIn("signed in", data["text"])

    def test_the_api_root_mentions_the_commands(self):
        response = self.client.get("/api")
        self.assertIn("/api/commands", response.json()["endpoints"])


class TestTheStateOfAWork(unittest.TestCase):
    """Whether a student handed a piece of work in.

    Google writes its states in capitals with underscores --
    ``TURNED_IN``, ``NOT_TURNED_IN`` -- and the two ends of that
    alphabet are one word apart.  So the reading has to be careful:
    "not turned in" contains "turned in", and a student must never be
    told they handed in something they did not.
    """

    def test_google_turns_the_state_into_words(self):
        self.assertEqual(
            commands.submission_state({"submission_state": "NOT_TURNED_IN"}),
            "not turned in",
        )

    def test_work_that_was_handed_in(self):
        self.assertTrue(commands.is_turned_in({"submission_state": "TURNED_IN"}))

    def test_work_that_was_not_handed_in(self):
        self.assertFalse(commands.is_turned_in({"submission_state": "NOT_TURNED_IN"}))

    def test_work_that_was_returned(self):
        self.assertTrue(commands.is_turned_in({"submission_state": "RETURNED"}))

    def test_work_that_was_graded(self):
        self.assertTrue(commands.is_given({"submission_state": "GRADED"}))

    def test_work_that_is_still_waiting(self):
        self.assertFalse(commands.is_turned_in({"submission_state": "CREATED"}))

    def test_the_words_still_work(self):
        self.assertTrue(commands.is_turned_in({"submission_state": "turned in"}))
        self.assertFalse(commands.is_turned_in({"submission_state": "not turned in"}))

    def test_the_missing_work_leaves_out_what_was_handed_in(self):
        records = Records(
            courses=[
                _course(
                    "ENG 105",
                    assignments=[
                        _work("Essay", due="2020-01-01", submission="TURNED_IN"),
                        _work("Lab", due="2020-01-01", submission="NOT_TURNED_IN"),
                    ],
                )
            ]
        )
        text = commands.BY_NAME["missing"].run(records).text
        self.assertIn("Lab", text)
        self.assertNotIn("Essay", text)


if __name__ == "__main__":
    unittest.main()
