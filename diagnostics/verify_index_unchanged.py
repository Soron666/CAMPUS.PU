"""Prove the index did not move.

The corpus pages were stripped of their inline base64 images to take
6 MB out of the submission bundle.  The strip was checked to leave the
extracted text identical on every page, but the only proof that matters
is that the *index* -- the chunks, the titles, the sections and the
citations -- is byte-for-byte what it was.

This rebuilds the index and compares it against a saved copy.

Run:
    python diagnostics/verify_index_unchanged.py snapshot
    python diagnostics/verify_index_unchanged.py compare
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from campus_pu.config import Settings
from campus_pu.corpus.store import IndexStore

SNAPSHOT = Path(__file__).resolve().parent / "index-snapshot.json"


def fingerprint(settings) -> dict:
    index = IndexStore(settings).load()
    rows = []
    for chunk in index.chunks:
        rows.append(
            "|".join(
                [
                    chunk.chunk_id,
                    chunk.doc_id,
                    chunk.title,
                    chunk.section or "",
                    str(chunk.page or ""),
                    chunk.text,
                ]
            )
        )
    joined = "\n".join(rows)
    return {
        "documents": len(index.documents),
        "chunks": len(index.chunks),
        "sha256": hashlib.sha256(joined.encode("utf-8")).hexdigest(),
        "first": rows[0][:120] if rows else "",
        "last": rows[-1][:120] if rows else "",
    }


def main() -> int:
    settings = Settings.from_env()
    mode = sys.argv[1] if len(sys.argv) > 1 else "compare"

    current = fingerprint(settings)

    if mode == "snapshot":
        SNAPSHOT.write_text(json.dumps(current, indent=2), encoding="utf-8")
        print(f"snapshot written: {current['sha256'][:16]}  ({current['chunks']} chunks)")
        return 0

    if not SNAPSHOT.exists():
        print("no snapshot to compare against")
        return 1
    saved = json.loads(SNAPSHOT.read_text(encoding="utf-8"))

    print(f"snapshot : {saved['sha256'][:16]}  ({saved['chunks']} chunks)")
    print(f"current  : {current['sha256'][:16]}  ({current['chunks']} chunks)")

    if saved["sha256"] == current["sha256"]:
        print("IDENTICAL -- the index did not move.")
        return 0

    print("DIFFERENT -- the index changed.")
    print(f"  saved first: {saved.get('first','')}")
    print(f"  now   first: {current.get('first','')}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
