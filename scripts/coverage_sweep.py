"""Coverage sweep: is a question really outside the corpus?

The unanswerable half of the benchmark is the half that can rot silently.
A question written from memory about a university site is often *answerable*
-- the site says it somewhere -- and a question that the retriever happens to
match strongly is a false test.

This script does not decide that on its own.  It retrieves the best evidence
for each question and writes it out so a human can read whether the corpus
actually answers the question.  The gate verdict (COVER / GAP) is reported
alongside, but the evidence text is the thing that settles it.

Usage::

    python scripts/coverage_sweep.py --questions benchmark/questions.json \
        --output diagnostics/coverage-sweep.md

    python scripts/coverage_sweep.py --extra diagnostics/candidates.txt \
        --output diagnostics/coverage-candidates.md
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from campus_pu.config import Settings  # noqa: E402
from campus_pu.corpus.store import IndexStore  # noqa: E402
from campus_pu.retrieval.hybrid import HybridRetriever  # noqa: E402
from campus_pu.textproc import content_tokens, tokenize  # noqa: E402


def _compact(text: str, limit: int = 420) -> str:
    flat = " ".join(text.split())
    if len(flat) <= limit:
        return flat
    return flat[:limit].rstrip() + "..."


def _question_coverage(question: str, evidence: str) -> tuple[float, list[str]]:
    """Fraction of the question's content words that appear in the evidence."""

    content = set(content_tokens(question))
    if not content:
        return 0.0, []
    evidence_tokens = set(tokenize(evidence))
    covered = {token for token in content if token in evidence_tokens}
    missing = sorted(content - covered)
    return len(covered) / len(content), missing


def main() -> int:
    parser = argparse.ArgumentParser(description="Coverage sweep over benchmark questions.")
    parser.add_argument("--questions", default="benchmark/questions.json")
    parser.add_argument("--extra", default=None, help="text file, one question per line")
    parser.add_argument("--output", default="diagnostics/coverage-sweep.md")
    parser.add_argument("--only", default=None, help="comma separated question ids")
    parser.add_argument("--top", type=int, default=4)
    args = parser.parse_args()

    settings = Settings.from_env()
    index = IndexStore(settings).load()
    retriever = HybridRetriever(index, settings)

    items: list[tuple[str, str, str]] = []  # (id, question, category)

    questions_path = ROOT / args.questions
    if questions_path.exists():
        payload = json.loads(questions_path.read_text(encoding="utf-8"))
        records = payload["questions"] if isinstance(payload, dict) else payload
        wanted = set(args.only.split(",")) if args.only else None
        for record in records:
            qid = record.get("id", "")
            if wanted and qid not in wanted:
                continue
            items.append((qid, record.get("question", ""), record.get("category", "")))

    if args.extra:
        extra_path = ROOT / args.extra
        for line in extra_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            items.append((f"C{len(items) + 1:03d}", line, "candidate"))

    lines: list[str] = [
        "# Coverage sweep",
        "",
        f"corpus: {len(index.documents)} documents, {len(index.chunks)} chunks",
        f"gate: confidence >= {settings.refuse_threshold}, "
        f"min lexical {settings.refuse_min_lexical}, "
        f"content coverage >= 0.5",
        "",
        "| id | question | gate | conf | cover |",
        "| --- | --- | --- | --- | --- |",
    ]

    details: list[str] = ["", "---", ""]
    cover = gap = 0

    for qid, question, category in items:
        result = retriever.search(question, top_k=max(args.top, settings.top_k_final))
        evidence = " ".join(hit.chunk.text for hit in result.hits)
        ratio, missing = _question_coverage(question, evidence)
        verdict = "COVER" if result.sufficient else "GAP"
        if verdict == "COVER":
            cover += 1
        else:
            gap += 1

        lines.append(
            f"| {qid} | {question} | {verdict} | {result.confidence:.3f} | {ratio:.2f} |"
        )
        details.append(f"### {qid} ({category}) - {verdict}")
        details.append("")
        details.append(f"**Q:** {question}")
        details.append("")
        details.append(
            f"gate: sufficient={result.sufficient} confidence={result.confidence:.3f} "
            f"lexical={result.lexical_confidence:.3f} dense={result.dense_confidence:.3f} "
            f"coverage={ratio:.2f}"
        )
        details.append(f"reason: {result.reason}")
        if missing:
            details.append(f"uncovered question terms: {', '.join(missing)}")
        details.append("")
        for hit in result.hits[: args.top]:
            chunk = hit.chunk
            where = chunk.section or chunk.title
            details.append(f"- `[{chunk.chunk_id}]` {where}")
            details.append(f"  > {_compact(chunk.text)}")
        details.append("")

    lines.append("")
    lines.append(f"**COVER {cover} / GAP {gap} / total {cover + gap}**")
    lines.append("")

    output_path = ROOT / args.output
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines + details), encoding="utf-8")
    print(f"wrote {output_path.relative_to(ROOT)}  COVER={cover} GAP={gap}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
