"""Does the new test really catch the fault it is written for?

A test that passes whether the rule is there or not is not pinning
anything.  So the rule is taken out for a moment, the test is run, and
the file is put back exactly as it was.

The file is saved and restored as bytes, so nothing about it changes.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP_PY = ROOT / "campus_pu" / "api" / "app.py"

GUARD = b"""                    if not sessions.holds(key, conversation):
                        continue
"""
WITHOUT = b"""                    if False:  # the rule is taken out for the check
                        continue
"""

MODULE = "tests.test_a_deleted_chat_stays_deleted"
NAMES = [
    MODULE + ".TestADeletedChatStaysDeleted.test_an_answer_that_is_on_its_way_does_not_put_the_chat_back",
    MODULE + ".TestADeletedChatStaysDeleted.test_the_chat_is_written_back_when_nothing_was_deleted",
]


def run() -> tuple[int, str]:
    done = subprocess.run(
        [sys.executable, "-m", "unittest", "-v", *NAMES],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return done.returncode, done.stderr


def main() -> None:
    original = APP_PY.read_bytes()
    if original.count(GUARD) != 1:
        raise SystemExit("the guard was found %d times" % original.count(GUARD))

    try:
        # 1. With the rule in place.
        code, out = run()
        print("=== with the rule ===")
        print(out[-1200:])
        print("the exit code with the rule was %d" % code)

        # 2. With the rule taken out.
        APP_PY.write_bytes(original.replace(GUARD, WITHOUT))
        code, out = run()
        print("=== without the rule ===")
        print(out[-1200:])
        print("the exit code without the rule was %d" % code)
    finally:
        APP_PY.write_bytes(original)
    print("the file was put back")


if __name__ == "__main__":
    main()
