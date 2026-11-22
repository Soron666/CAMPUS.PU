"""Check that the shipped state is exactly what the report claims.

Corpus size, index portability, leftover files from the browser check and
the account database are all read from disk, not remembered.
"""

from __future__ import annotations

import json
import pathlib
import re
import sqlite3
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    problems: list[str] = []

    chunks = (ROOT / "index" / "chunks.jsonl").read_text(encoding="utf-8").splitlines()
    # The path fields are what must not name a machine. A raw-text scan
    # of the JSON is useless here: a document that ends a line with a
    # colon produces ":\r\n" in the JSON text, which looks like a drive
    # letter and is not one.
    docs_raw = json.loads((ROOT / "index" / "documents.json").read_text(encoding="utf-8"))
    docs = docs_raw if isinstance(docs_raw, list) else list(docs_raw.get("documents", docs_raw))
    print(f"index: {len(docs)} documents, {len(chunks)} chunks")
    if len(docs) != 84 or len(chunks) != 490:
        problems.append(f"index is {len(docs)}/{len(chunks)}, expected 84/490")

    machine = re.compile(r"^[A-Za-z]:[\\/]|^/|^\\\\")
    named = []
    for doc in docs:
        path = str(doc.get("path") or "")
        if machine.match(path) or "minimax-agent" in path or "minimax" in path:
            named.append((doc.get("doc_id"), path))
    print(f"document paths that name a machine: {len(named)}")
    for doc_id, path in named[:5]:
        print(f"    {doc_id} -> {path}")
    if named:
        problems.append(f"{len(named)} document paths name a machine")

    relative = [d for d in docs if str(d.get("path") or "").startswith(("corpus/", "corpus\\"))]
    print(f"document paths relative to the project: {len(relative)} of {len(docs)}")

    manual = ROOT / "corpus" / "manual" / "documents"
    leftovers = sorted(p.name for p in manual.glob("*")) if manual.exists() else []
    print(f"corpus/manual leftovers: {leftovers if leftovers else 'none'}")
    if leftovers:
        problems.append(f"the browser check left {leftovers}")

    db_path = ROOT / "data" / "accounts.db"
    if db_path.exists():
        db = sqlite3.connect(db_path)
        for table in ("users", "sessions", "records", "corrections"):
            try:
                count = db.execute(f"select count(*) from {table}").fetchone()[0]
            except sqlite3.Error:
                count = "n/a"
            print(f"accounts.db {table}: {count}")
            if isinstance(count, int) and count:
                problems.append(f"{table} still has {count} rows")
        db.close()
    else:
        print("accounts.db: not present")

    if problems:
        print()
        for p in problems:
            print("PROBLEM:", p)
        return 1
    print()
    print("the shipped state is clean and matches the report")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
