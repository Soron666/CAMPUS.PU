"""Run every CAMPUS.PU test suite.

    python run_tests.py            run everything
    python run_tests.py test_bm25  run one module
    python run_tests.py -v         verbose
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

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
