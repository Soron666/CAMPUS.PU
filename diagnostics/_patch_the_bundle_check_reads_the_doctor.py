"""Make the bundle check read the doctor properly and keep its own accounts.

Two faults, both found by running the check against a real bundle.

**The check read the answers as if they were complaints.**  The doctor
answers two probe questions and prints the answers, and an answer is
markdown: it has its own ``- `` bullets.  The check looked for every
line that starts with a dash and called it a problem, so a bundle whose
doctor said "everything checks out" failed with the doctor's own answer
about the BSc in CSE credit hours.  The complaints live under the
PROBLEMS heading, so that is where they are read from now.

**The check wrote into the student's own accounts.**  The accounts live
in one place on the machine now, so the extracted copy shared the
student's place: the check made its throwaway account in the student's
database, and the second run of the check found that account already
there and refused to make it again -- which took down every personal
layer check with it.  The check now gets a place of its own, and the
bundle is checked the way a new student finds it: no key, no account,
no connection, and nothing left behind.

Run this once; it is atomic per file.
"""

from __future__ import annotations

import pathlib
import sys

TARGET = pathlib.Path(
    r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu\diagnostics\verify_bundle.py"
)

MARKER = "def doctor_problems(out: str) -> list[str]:"

OLD_PARSING = '''        problems = [
            line.strip()
            for line in out.splitlines()
            if line.strip().startswith("- ")
        ]
        allowed = [line for line in problems if "no Gemini API key" in line]
'''

NEW_PARSING = '''        problems = doctor_problems(out)
        allowed = [
            line for line in problems if any(c in line for c in MACHINE_COMPLAINTS)
        ]
'''

OLD_HELPERS = '''def run(cmd: list[str], cwd: Path, timeout: int = 900) -> tuple[int, str]:
'''

NEW_HELPERS = '''#: The complaints the doctor may make about the **machine** rather than
#: about the bundle.  A key that was never shipped is not a defect of
#: the bundle; neither is a machine whose packages differ from the ones
#: the index was built with -- that machine simply answers by keyword
#: until the index is rebuilt there.  Every other complaint is a defect.
MACHINE_COMPLAINTS = ("no Gemini API key", "different embedding model")


def doctor_problems(out: str) -> list[str]:
    """The doctor's complaints, and nothing else.

    The doctor answers two probe questions and prints the answers, and an
    answer is markdown: it carries its own ``- `` bullets.  Reading every
    line that starts with a dash therefore found the *answers*, not the
    problems, and a bundle that was perfectly fine failed the check with
    the doctor's own answer about the credit hours.  The complaints live
    under the PROBLEMS heading, so that is where they are read from --
    and when the heading is not there, the doctor had no complaints.
    """

    problems: list[str] = []
    under = False
    for line in out.splitlines():
        stripped = line.strip()
        if stripped == "PROBLEMS":
            under = True
            continue
        if not under:
            continue
        if stripped.startswith("- "):
            problems.append(stripped[2:].strip())
        elif stripped and set(stripped) != {"-"}:
            # The rule under the heading is a line of dashes; anything
            # else after the complaints means the section has ended.
            break
    return problems


def run(cmd: list[str], cwd: Path, timeout: int = 900) -> tuple[int, str]:
'''

OLD_EXTRACT = '''        print(f"extracted {len(names)} entries to {project}\\n")

        print("-- the project sees itself --")
'''

NEW_EXTRACT = '''        print(f"extracted {len(names)} entries to {project}\\n")

        # The accounts live in one place on the machine now, so every copy
        # reads and writes the same place -- this extracted copy included.
        # The check would then make its throwaway account in the
        # student's own database, and the second run of the check would
        # find that account already there and refuse to make it again,
        # which takes down every personal layer check with it.  The check
        # gets a place of its own, and the bundle is then checked the way
        # a new student finds it: no key, no account, no connection, and
        # nothing left behind.
        accounts_dir = root / "accounts"
        accounts_dir.mkdir(parents=True, exist_ok=True)
        os.environ["CAMPUS_PU_ACCOUNTS_DIR"] = str(accounts_dir)

        print("-- the project sees itself --")
'''


def patch(text: str) -> str:
    """Put the two repairs into the file."""

    if MARKER in text:
        return text  # already done

    for old, new in (
        (OLD_HELPERS, NEW_HELPERS),
        (OLD_PARSING, NEW_PARSING),
        (OLD_EXTRACT, NEW_EXTRACT),
    ):
        if old not in text:
            raise SystemExit(f"the file does not contain what was expected:\n{old[:120]}")
        text = text.replace(old, new, 1)
    return text


def main() -> int:
    raw = TARGET.read_bytes()
    text = raw.decode("utf-8").replace("\r\n", "\n")
    patched = patch(text)
    if patched == text:
        print("already done")
        return 0
    # The file is LF, and it stays LF.
    TARGET.write_bytes(patched.encode("utf-8"))
    print("patched", TARGET)
    return 0


if __name__ == "__main__":
    sys.exit(main())
