"""Compare the extracted text of the admissions pages.

Run:
    python diagnostics/compare_admissions.py
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from campus_pu.corpus.loaders import load_document
from campus_pu.config import Settings


def main() -> int:
    settings = Settings.from_env()
    corpus = Path(settings.corpus_dir)
    for path in sorted(corpus.rglob("admissions-apply*.html")):
        loaded = load_document(path)
        body = "\n\n".join(page.text for page in loaded.pages)
        digest = hashlib.sha256(body.encode("utf-8")).hexdigest()[:12]
        blocks = [page.text for page in loaded.pages if page.text.strip()]
        unique = len({hashlib.sha256(b.encode()).hexdigest() for b in blocks})
        print(f"{path.name:44} blocks={len(blocks):4d} unique={unique:4d} chars={len(body):6d} sha={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
