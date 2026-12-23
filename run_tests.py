"""Run every CAMPUS.PU test suite.

    python run_tests.py            run everything
    python run_tests.py test_bm25  run one module
    python run_tests.py -v         verbose
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

# The open-web search is off for the test run.
#
# The tests are about what the assistant does with the documents it has,
# and a search would put the internet between the test and the answer:
# the suite would depend on whether DuckDuckGo was reachable, a test
# that expects a refusal would get an answer on a good day and a refusal
# on a bad one, and a machine with no route out would fail the build.
# The web search has its own tests, and they stub the network.
os.environ["CAMPUS_PU_WEB_SEARCH"] = "0"

# The accounts live in one place on the machine now, so that a
# connection a student made once is a connection they keep -- and that
# place must never be the one the student actually uses.  The suite
# gets its own, in a temporary directory, before anything is imported:
# the default is worked out when the settings are first built.
_TEST_ACCOUNTS = Path(tempfile.mkdtemp(prefix="campus-pu-test-accounts-"))
os.environ["CAMPUS_PU_ACCOUNTS_DIR"] = str(_TEST_ACCOUNTS)

os.environ["CAMPUS_PU_DATA_DIR"] = tempfile.mkdtemp(prefix="campus-pu-test-data-")

from campus_pu.util import ensure_ascii_stream  # noqa: E402


def main(argv: list[str]) -> int:
    ensure_ascii_stream()
    verbosity = 2 if "-v" in argv or "--verbose" in argv else 1
    selected = [arg for arg in argv if not arg.startswith("-")]

    loader = unittest.TestLoader()
    if selected:
        suite = unittest.TestSuite()
        for name in selected:
            module = name if name.startswith("test_") else f"test_{name}"
            suite.addTests(loader.loadTestsFromName(module))
    else:
        suite = loader.discover(str(ROOT / "tests"), pattern="test_*.py", top_level_dir=str(ROOT))

    runner = unittest.TextTestRunner(verbosity=verbosity, buffer=False)
    result = runner.run(suite)

    print()
    print("=" * 62)
    total = result.testsRun
    failed = len(result.failures) + len(result.errors)
    print(f"CAMPUS.PU test suites: {total} tests, {failed} failed")
    if failed:
        print("=" * 62)
        for case, trace in result.failures + result.errors:
            print(f"\nFAILED {case}\n{trace}")
    print("=" * 62)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
