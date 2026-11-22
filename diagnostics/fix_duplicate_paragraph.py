"""Remove a paragraph that was written twice into the build report."""

from __future__ import annotations

import sys
from pathlib import Path

REPORT = Path("docs/BUILD_REPORT.md")

PARAGRAPH = """This is the **v6** run: the shipped system, on the corrected benchmark,
with the tables read as tables (\u00a75.30), the site's menus skipped
(\u00a75.31), the refusal gate recalibrated against this corpus (\u00a75.35) and
the fallback's specific-term rule fixed (\u00a75.36).
"""


def main() -> int:
    text = REPORT.read_bytes().decode("utf-8").replace("\r\n", "\n")
    doubled = PARAGRAPH + "\n" + PARAGRAPH
    if doubled not in text:
        print("the doubled paragraph was not found")
        return 1
    text = text.replace(doubled, PARAGRAPH, 1)
    REPORT.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    data = REPORT.read_bytes()
    crlf = data.count(b"\r\n")
    print(f"fixed; CRLF {crlf}, bare LF {data.count(chr(10).encode()) - crlf}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
