"""Measure the retrieval side of the benchmark, without the model.

The 160-question benchmark is the project's measurement, but it needs
the model: a question that reaches the gate is answered by a model, and
only the answer can be checked.  The free tier's daily quota runs out
long before 160 questions are answered, and a run full of HTTP 429 is
not a measurement at all.

So this script measures the half that does not need a model: the
retrieval and the gate.  For every question it asks the retriever what
it found and the gate whether that is enough, and it reports four
numbers.

* **answerable questions the gate opens** -- out of 120.  A gate that
  opens on too few is refusing questions the corpus answers.
* **unanswerable questions the gate opens** -- out of 40.  A gate that
  opens on too many lets the model answer questions the corpus does not
  hold, which is the failure the whole design exists to prevent.
* **the expected document in the top five** -- out of 120.  The
  retrieval recall, which is what a change to the query expansion moves.
* **the expected document in the top six** -- out of 120.  The same,
  one passage further down, which is the number the model actually
  sees.

The first two are the gate, and they are the numbers that decide
whether a change ships.  The last two are the retrieval, and they say
where a change made its difference.

Usage::

    python diagnostics/measure_retrieval.py
    python diagnostics/measure_retrieval.py --index "C:\\path\\to\\index"
    python diagnostics/measure_retrieval.py --before before.json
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
from campus_pu.eval.runner import _documents_match  # noqa: E402
from campus_pu.retrieval.hybrid import HybridRetriever  # noqa: E402


def load_questions(path: Path) -> list[dict]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(payload, dict):
        return list(payload.get("questions") or [])
    return list(payload)


def measure(
    retriever: HybridRetriever,
    questions: list[dict],
    *,
    top_k: int = 5,
) -> dict:
    """The four numbers, plus the per-question detail."""

    answerable_open = 0
    answerable_total = 0
    unanswerable_open = 0
    unanswerable_total = 0
    expected_in_top = 0
    expected_in_top_six = 0
    expected_total = 0

    detail: list[dict] = []

    for question in questions:
        text = str(question.get("question", ""))
        result = retriever.search(text, top_k=retriever.settings.top_k_final)
        titles = [hit.chunk.title for hit in result.hits]
        expected = list(question.get("expected_documents") or [])

        opened = bool(result.sufficient)
        if question.get("answerable"):
            answerable_total += 1
            answerable_open += 1 if opened else 0
        else:
            unanswerable_total += 1
            unanswerable_open += 1 if opened else 0

        in_top = False
        in_top_six = False
        if expected:
            expected_total += 1
            in_top = any(_documents_match(title, expected) for title in titles[:top_k])
            in_top_six = any(
                _documents_match(title, expected) for title in titles[:6]
            )
            expected_in_top += 1 if in_top else 0
            expected_in_top_six += 1 if in_top_six else 0

        detail.append(
            {
                "id": question.get("id", ""),
                "question": text,
                "answerable": bool(question.get("answerable")),
                "gate_opened": opened,
                "reason": result.reason,
                "expected_in_top": in_top,
                "expected_in_top_six": in_top_six,
                "top_titles": titles[:6],
            }
        )

    return {
        "answerable_gate_open": answerable_open,
        "answerable_total": answerable_total,
        "unanswerable_gate_open": unanswerable_open,
        "unanswerable_total": unanswerable_total,
        "expected_in_top": expected_in_top,
        "expected_in_top_six": expected_in_top_six,
        "expected_total": expected_total,
        "detail": detail,
    }


def summarise(report: dict) -> str:
    lines = [
        "CAMPUS.PU -- retrieval-side measurement",
        "",
        f"  answerable questions the gate opens : "
        f"{report['answerable_gate_open']}/{report['answerable_total']}",
        f"  unanswerable questions the gate opens: "
        f"{report['unanswerable_gate_open']}/{report['unanswerable_total']}",
        f"  expected document in the top 5      : "
        f"{report['expected_in_top']}/{report['expected_total']}",
        f"  expected document in the top 6      : "
        f"{report['expected_in_top_six']}/{report['expected_total']}",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", default="", help="the index directory")
    parser.add_argument(
        "--questions",
        default=str(ROOT / "benchmark" / "questions.json"),
        help="the benchmark questions",
    )
    parser.add_argument("--output", default="", help="write the full report here")
    parser.add_argument("--before", default="", help="a previous report to compare")
    args = parser.parse_args()

    settings = Settings()
    if args.index:
        settings.index_dir = Path(args.index)

    index = IndexStore(settings).load()
    retriever = HybridRetriever(index, settings)
    questions = load_questions(Path(args.questions))
    report = measure(retriever, questions)

    print(summarise(report))
    print(f"  index                            : {settings.index_dir}")
    print(f"  documents / chunks               : {len(index.documents)} / {len(index.chunks)}")

    if args.before:
        previous = json.loads(Path(args.before).read_text(encoding="utf-8"))
        print("")
        print("  against the previous report:")
        for key in (
            "answerable_gate_open",
            "unanswerable_gate_open",
            "expected_in_top",
            "expected_in_top_six",
        ):
            was = previous.get(key)
            now = report.get(key)
            mark = "same" if was == now else "MOVED"
            print(f"    {key:26} {was} -> {now}   {mark}")

    if args.output:
        Path(args.output).write_text(
            json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8"
        )
        print(f"  written                          : {args.output}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
