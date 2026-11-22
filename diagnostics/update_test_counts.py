"""Update the test count in the two files that quote it.

The report is CRLF, so it goes through this script; the quickstart is
LF, so it is written directly.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs" / "BUILD_REPORT.md"
QUICKSTART = ROOT / "QUICKSTART.md"
README = ROOT / "README.md"

PAIRS = [
    ("| Tests | 277 tests, no network, no model, no GPU |",
     "| Tests | 282 tests, no network, no model, no GPU |"),
    ("python run_tests.py                                 # 277 tests",
     "python run_tests.py                                 # 282 tests"),
]


def main() -> int:
    text = REPORT.read_text(encoding="utf-8", newline="")
    if "\r\n" not in text:
        print("the report is not CRLF; refusing to touch it")
        return 1
    for old, new in PAIRS:
        if old not in text:
            print(f"not found: {old[:60]}")
            continue
        text = text.replace(old, new, 1)
    REPORT.write_text(text, encoding="utf-8", newline="")

    quick = QUICKSTART.read_text(encoding="utf-8")
    quick = quick.replace(
        "run the test suite (277 tests)", "run the test suite (282 tests)"
    )
    QUICKSTART.write_text(quick, encoding="utf-8", newline="")
    print("the counts are updated")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
