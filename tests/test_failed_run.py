"""A run in which the system failed is not a measurement.

The evaluation counts a question the system could not answer at all as a
*system error*, and excludes it from the answer and refusal rates -- a
failed request is not a refusal.  That is the right way to score it, but
it has a dangerous consequence: a run in which the model server died
halfway through still produces a report, and the report's headline
numbers look perfectly ordinary.  They describe fewer questions than the
set contains.

The command line therefore refuses to call such a run a success: it
prints what happened and exits non-zero.

This happened for real.  Two evaluation slices run concurrently on one
CPU brought the Ollama server down, and the run continued against a dead
server until it was noticed.
"""

from __future__ import annotations

import argparse
import io
import unittest
from contextlib import redirect_stdout
from unittest import mock

from campus_pu.cli import cmd_eval
from campus_pu.config import Settings
from campus_pu.eval.metrics import Metrics
from campus_pu.eval.runner import EvalReport, QuestionResult


class _FakeIndex:
    """Just enough of the index for the command line to summarise."""

    def summary(self) -> dict:
        return {"documents": 1, "chunks": 1}


def _args(**overrides) -> argparse.Namespace:
    base = dict(
        questions=None,
        limit=0,
        start=0,
        output=None,
        workers=1,
        verbose=False,
    )
    base.update(overrides)
    return argparse.Namespace(**base)


def _result(provider: str) -> QuestionResult:
    return QuestionResult(
        id="q1",
        question="?",
        answerable=True,
        category="test",
        provider=provider,
        model="m",
    )


class TestAFailedRunIsNotAMeasurement(unittest.TestCase):
    def _run(self, errors: int, providers: list[str] | None = None) -> tuple[int, str]:
        report = EvalReport()
        report.metrics = Metrics()
        report.metrics.errors = errors
        report.metrics.total = 40
        report.metrics.answered = 10
        report.metrics.refused = 5
        report.provider = (providers or ["ollama"])[0]
        report.results = [_result(p) for p in (providers or ["ollama"])]

        captured = io.StringIO()
        with mock.patch("campus_pu.eval.runner.run_benchmark", return_value=report), \
             mock.patch("campus_pu.cli._load", return_value=(_FakeIndex(), None)), \
             mock.patch("campus_pu.cli.build_provider"), \
             mock.patch("campus_pu.cli.build_assistant"), \
             redirect_stdout(captured):
            code = cmd_eval(_args(), Settings.from_env())
        return code, captured.getvalue()

    def test_a_clean_run_succeeds(self):
        code, output = self._run(errors=0)

        self.assertEqual(code, 0)
        self.assertNotIn("WARNING", output)

    def test_a_run_with_system_errors_is_flagged_and_fails(self):
        code, output = self._run(errors=7)

        self.assertEqual(code, 2)
        self.assertIn("WARNING", output)
        self.assertIn("7 question(s)", output)
        self.assertIn("not a measurement", output)

    def test_the_warning_names_the_likely_cause(self):
        _, output = self._run(errors=3)

        self.assertIn("Ollama", output)

    def test_a_run_that_mixed_backends_is_refused(self):
        """The `auto` chain resolved to the fallback, silently."""

        code, output = self._run(errors=0, providers=["ollama", "extractive"])

        self.assertEqual(code, 2)
        self.assertIn("MIXED PROVIDERS", output)
        self.assertIn("extractive", output)
        self.assertIn("not a measurement", output)

    def test_a_run_on_one_backend_is_accepted(self):
        code, output = self._run(errors=0, providers=["ollama", "ollama"])

        self.assertEqual(code, 0)
        self.assertNotIn("MIXED PROVIDERS", output)


if __name__ == "__main__":
    unittest.main()
