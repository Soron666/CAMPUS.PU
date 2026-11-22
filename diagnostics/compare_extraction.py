"""Prove that the class-based furniture skip removes navigation only.

The HTML loader now recognises site furniture by class name as well as by
tag name.  That is a dangerous thing to add: a class rule that is one
token too wide silently deletes real content, and the deletion is
invisible in the index -- it just makes some questions unanswerable.

This script extracts every page twice, once with the class rule disabled
(the old behaviour) and once with it enabled, and reports the text that
disappeared.  A line is *expected* to disappear if it looks like a
navigation label: short, no numbers, no sentence.  Anything else is
flagged as possible content loss and must be looked at by hand.
"""

from __future__ import annotations

import collections
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from campus_pu.corpus.loaders import _TextExtractor  # noqa: E402

DIGITS = re.compile(r"\d")


class _OldExtractor(_TextExtractor):
    """The previous behaviour: tag names only, no class rule."""

    @classmethod
    def _is_furniture(cls, tag, attrs) -> bool:
        return tag in cls.SKIP or tag in cls.NON_CONTENT


def extract(source: str, extractor_cls) -> str:
    parser = extractor_cls()
    try:
        parser.feed(source)
        parser.close()
    except Exception:
        return ""
    return parser.text()


def looks_like_navigation(line: str) -> bool:
    """A nav label: a few words, no figures, not a sentence."""

    stripped = line.strip()
    if not stripped:
        return True
    if DIGITS.search(stripped):
        return False
    words = stripped.split()
    if len(words) > 7:
        return False
    if stripped.endswith((".", "?", "!")):
        return False
    return True


def main() -> int:
    files = sorted(Path("corpus/web").glob("*.html"))
    if not files:
        print("no html files under corpus/web")
        return 1

    removed_counter: collections.Counter[str] = collections.Counter()
    flagged: list[tuple[str, str]] = []
    before_chars = after_chars = 0

    for path in files:
        source = path.read_text(encoding="utf-8", errors="replace")
        old = extract(source, _OldExtractor)
        new = extract(source, _TextExtractor)
        before_chars += len(old)
        after_chars += len(new)

        old_lines = collections.Counter(
            line.strip() for line in old.split("\n\n") if line.strip()
        )
        new_lines = collections.Counter(
            line.strip() for line in new.split("\n\n") if line.strip()
        )
        lost = old_lines - new_lines
        for line, count in lost.items():
            removed_counter[line] += count
            if not looks_like_navigation(line):
                flagged.append((path.name, line))

    total_removed = sum(removed_counter.values())
    print(f"pages                 : {len(files)}")
    print(f"characters before     : {before_chars:,}")
    print(f"characters after      : {after_chars:,}  "
          f"({after_chars / max(before_chars, 1):.1%} kept)")
    print(f"lines removed         : {total_removed:,}")
    print(f"distinct lines removed: {len(removed_counter):,}")
    print(f"FLAGGED for review    : {len(flagged):,}")
    print()

    if flagged:
        print("--- lines that do not look like navigation ---")
        for name, line in flagged[:80]:
            print(f"  [{name}] {line[:160]}")
        print()

    print("--- most common removed lines (navigation) ---")
    for line, count in removed_counter.most_common(25):
        print(f"  x{count:<5d} {line[:100]}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
