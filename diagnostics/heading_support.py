"""How much of the citation-accuracy drop is the heading being left out?

A chunk records the section it came from, but the section's *text* is
not part of the chunk's text.  So a passage that answers "who is the
chairman" -- a card headed "Professor Dr. Mir Mohammad Azad" -- does not
contain the name, and a citation pointing at it looks unsupported even
though the document says so.

This re-verifies the stored answers of a report against the current
index twice: once as they are, and once with the section heading
treated as part of the passage.  The difference is the number of
citations that the heading alone would rescue.

Run:
    python diagnostics/heading_support.py reports/v5-eval-gemma3-1b.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from campus_pu.config import Settings
from campus_pu.corpus.store import IndexStore
from campus_pu.eval.metrics import answer_keyword_recall  # noqa: F401
from campus_pu.grounding.citations import verify_citations
from campus_pu.textproc import content_tokens


def main() -> int:
    report_path = Path(sys.argv[1])
    payload = json.loads(report_path.read_text(encoding="utf-8"))
    results = payload.get("results", [])

    index = IndexStore(Settings.from_env()).load()
    chunks = {chunk.chunk_id: chunk for chunk in index.chunks}

    total = 0
    supported_now = 0
    supported_with_heading = 0
    rescued = []
    missing_chunk = 0

    for row in results:
        answer_text = row.get("answer_text") or ""
        if not answer_text or row.get("refused") or row.get("failed"):
            continue

        sources = {}
        folded = {}
        for position, chunk_id in enumerate(row.get("retrieved_chunk_ids", [])[:6], start=1):
            chunk = chunks.get(chunk_id)
            if chunk is None:
                missing_chunk += 1
                continue
            label = f"S{position}"
            sources[label] = chunk.text
            heading = (chunk.section or "").strip()
            if heading and heading.lower() not in chunk.text.lower():
                folded[label] = f"{heading}\n{chunk.text}"
            else:
                folded[label] = chunk.text

        if not sources:
            continue

        report = verify_citations(answer_text, sources)
        if not report or not report.total:
            continue

        total += report.total
        supported_now += report.supported

        # The same verification, with the heading folded into the passage.
        folded_report = verify_citations(answer_text, folded)
        if folded_report:
            supported_with_heading += folded_report.supported
            if folded_report.supported > report.supported:
                rescued.append((row["id"], folded_report.supported - report.supported))

    print(f"report                    : {report_path}")
    print(f"citations checked         : {total}")
    print(f"supported as they are     : {supported_now}  ({supported_now / max(1, total):.3f})")
    print(f"supported with the heading: {supported_with_heading}  "
          f"({supported_with_heading / max(1, total):.3f})")
    print(f"rescued by the heading    : {supported_with_heading - supported_now}")
    if missing_chunk:
        print(f"(chunks no longer in the index, skipped: {missing_chunk})")
    if rescued:
        print()
        print("questions where the heading changes the verdict:")
        for qid, gain in sorted(rescued, key=lambda r: -r[1])[:20]:
            print(f"  {qid:6} +{gain}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
