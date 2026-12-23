import unittest
from types import SimpleNamespace

from campus_pu.grounding.answerer import SUPPLIED_AUTHORITIES, GroundedAssistant


class TestAYearIsRespected(unittest.TestCase):
    def test_a_mark_sheet_does_not_answer_for_another_year(self):
        chunk = SimpleNamespace(
            authority=next(iter(SUPPLIED_AUTHORITIES)),
            title="CSE403.17 marks till mid.pdf",
            text="CSE403-17 Evaluations; Mid Exam: 25",
        )
        prepared = SimpleNamespace(
            question="mid exam 2027",
            hits=[SimpleNamespace(chunk=chunk)],
            groups={},
            named_course="",
            register=[],
        )
        assistant = GroundedAssistant.__new__(GroundedAssistant)
        self.assertIsNone(assistant._supplied_passage(prepared))
