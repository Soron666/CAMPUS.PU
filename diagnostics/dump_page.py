"""Dump every block of one admissions page.

Run:
    python diagnostics/dump_page.py corpus/web/admissions-apply-tuition-fee.html
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from campus_pu.corpus.loaders import load_document


def main() -> int:
    target = sys.argv[1] if len(sys.argv) > 1 else "corpus/web/admissions-apply-tuition-fee.html"
    loaded = load_document(Path(target))
    print(f"{target}  title={loaded.title!r}  blocks={len(loaded.pages)}")
    for index, page in enumerate(loaded.pages):
        body = " ".join(page.text.split())
        if not body:
            continue
        print(f"[{index:3d}] sec={str(page.section)[:34]!r:38} {body[:150]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
