"""Check that stripping inline base64 images does not change the text.

The corpus stores the pages as fetched, and two of them carry inline
base64 photographs worth 5.6 MB between them.  The HTML text extractor
only reads what is between the tags, so removing the data URIs should
leave the extracted text byte-identical -- and therefore the index, the
citations and the whole measurement untouched.

This proves it on every corpus page rather than assuming it.

Run:
    python diagnostics/check_strip_base64.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from campus_pu.corpus.loaders import load_document
from campus_pu.config import Settings

#: A data URI carrying a base64 payload.
DATA_URI = re.compile(
    r"(data:[A-Za-z0-9.+-]+/[A-Za-z0-9.+-]*;base64,)([A-Za-z0-9+/=\s]{200,})",
    re.MULTILINE,
)


def strip_base64(text: str) -> tuple[str, int]:
    """Remove the payloads, keep a short marker so the page still reads."""

    count = 0

    def replace(match: re.Match[str]) -> str:
        nonlocal count
        count += 1
        return f"{match.group(1)}[removed by CAMPUS.PU: inline image, {len(match.group(2))} chars]"

    return DATA_URI.sub(replace, text), count


def main() -> int:
    corpus = Path(Settings.from_env().corpus_dir)
    pages = sorted(corpus.rglob("*.html"))
    changed_files = 0
    removed = 0
    mismatched: list[str] = []
    saved = 0

    for path in pages:
        raw = path.read_text(encoding="utf-8", errors="replace")
        stripped, count = strip_base64(raw)
        if not count:
            continue
        changed_files += 1
        removed += count
        saved += len(raw) - len(stripped)

        before = load_document(path).text
        temporary = path.with_suffix(".stripcheck.html")
        temporary.write_text(stripped, encoding="utf-8")
        after = load_document(temporary).text
        temporary.unlink()

        if before != after:
            mismatched.append(f"{path.name}: {len(before)} -> {len(after)} chars")

    print(f"pages with inline images : {changed_files}")
    print(f"images removed           : {removed}")
    print(f"bytes saved              : {saved / 1_048_576:.2f} MB")
    if mismatched:
        print("EXTRACTED TEXT CHANGED -- do not strip:")
        for line in mismatched:
            print("  " + line)
        return 1
    print("extracted text           : identical for every page")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
