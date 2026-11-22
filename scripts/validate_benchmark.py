"""Benchmark validator: is every question actually answerable from the corpus?

A benchmark is a measurement instrument.  If the instrument is wrong, the
numbers it produces are wrong, and no amount of model quality fixes that.
This script is the instrument check.

The rules
---------
R1  *Corpus-grounded answer.*  Every expected keyword of an answerable
    question must actually occur in the corpus.  A keyword the corpus never
    says makes the question unanswerable as written, whatever the model does.

R2  *Right document.*  Every expected keyword must occur in one of the
    question's ``expected_documents``.  The retriever is scored against that
    list, so a keyword that lives on a different page can never count as a
    retrieval hit, and the question is scored against a document the system
    was never asked to find.

R3  *Answer in the corpus.*  For unanswerable questions, the corpus must be
    silent.  This is reported by the coverage sweep (retrieval + evidence),
    not decided here.

R4  *Keyword normalisation.*  Matching ignores case, punctuation and
    thousands separators, so ``3,000/-`` and ``3000`` are the same fact.
    This is not leniency about facts -- it is refusing to fail a correct
    answer over typography.

The script reports defects and can emit repairs; it never silently edits
the benchmark.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from campus_pu.corpus.store import IndexStore  # noqa: E402
from campus_pu.config import Settings  # noqa: E402


def normalize(text: str) -> str:
    """Fold away typography that carries no meaning."""

    folded = (text or "").casefold()
    folded = folded.replace("’", "'").replace("‘", "'")
    folded = re.sub(r"(?<=\d),(?=\d)", "", folded)  # 3,000 -> 3000
    folded = re.sub(r"(?<=\d)-(?=\d)", "", folded)  # 1766-554433 -> 1766554433
    folded = re.sub(r"[‐-―−]", "-", folded)
    folded = re.sub(r"\s+", " ", folded)
    return folded.strip()


def keyword_present(keyword: str, haystack: str) -> bool:
    """Is the keyword present, allowing for number/punctuation formatting?"""

    needle = normalize(keyword)
    if not needle:
        return True
    # A bare number must match a whole number, not a fragment of a longer
    # one: "900" must not be satisfied by the fee "432,900", and "140" must
    # not be satisfied by the decimal "140.5".  A trailing full stop is a
    # sentence, not part of the number.
    if re.fullmatch(r"[\d.]+", needle):
        return re.search(rf"(?<![\d.]){re.escape(needle)}(?!\d|\.\d)", haystack) is not None
    if needle in haystack:
        return True
    return False


BANGLA = re.compile(r"[\u0980-\u09ff]")


def variant_is_admissible(canonical: str, variant: str, corpus_text: str) -> bool:
    """Is this alternative a legitimate other surface form of the fact?

    Two kinds are allowed:

    * the variant is itself stated somewhere in the corpus, or
    * the canonical is written in Bangla and the variant is the Latin
      script form of the same term -- the corpus contains both scripts and
      a student may answer in either.

    Anything else would be a way to make a question easier to pass without
    making it a different question, which is exactly what a benchmark must
    not do.
    """

    if keyword_present(variant, corpus_text):
        return True
    # The same term written in the other script.
    return bool(BANGLA.search(canonical)) != bool(BANGLA.search(variant))


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate the benchmark against the corpus.")
    parser.add_argument("--questions", default="benchmark/questions.json")
    parser.add_argument("--output", default="diagnostics/benchmark-validation.md")
    parser.add_argument("--json", dest="json_output", default="diagnostics/benchmark-validation.json")
    args = parser.parse_args()

    settings = Settings.from_env()
    index = IndexStore(settings).load()

    corpus_text = normalize(" ".join(chunk.text for chunk in index.chunks))

    documents: dict[str, dict] = {d.doc_id: d for d in index.documents}
    title_to_docs: dict[str, list[str]] = {}
    for doc in index.documents:
        title_to_docs.setdefault(doc.title, []).append(doc.doc_id)

    doc_text: dict[str, str] = {}
    for chunk in index.chunks:
        # A fact can live in a chunk's heading rather than its body --
        # a person's name is often the card title of the alumni page.
        header = f" {chunk.title} {chunk.section or ''} "
        doc_text[chunk.doc_id] = doc_text.get(chunk.doc_id, "") + header + chunk.text
    doc_text = {k: normalize(v) for k, v in doc_text.items()}

    questions_path = ROOT / args.questions
    payload = json.loads(questions_path.read_text(encoding="utf-8"))
    records = payload["questions"] if isinstance(payload, dict) else payload

    defects: list[dict] = []
    repairs: list[dict] = []

    for record in records:
        qid = record.get("id", "")
        if not record.get("answerable", True):
            continue
        keywords = [k for k in record.get("expected_keywords", []) if k and k.strip()]
        alternatives = record.get("keyword_alternatives", {}) or {}

        # R1 -- is the expected answer in the corpus at all?
        absent = [k for k in keywords if not keyword_present(k, corpus_text)]
        if absent:
            defects.append(
                {
                    "id": qid,
                    "question": record.get("question", ""),
                    "rule": "R1",
                    "severity": "blocking",
                    "detail": f"expected keyword(s) absent from the entire corpus: {absent}",
                    "repair": "replace the question with one the corpus answers",
                }
            )
            continue

        # R2 -- is the keyword in the document the retriever is scored against?
        expected_titles = record.get("expected_documents", [])
        target_ids: list[str] = []
        for title in expected_titles:
            target_ids.extend(title_to_docs.get(title, []))
        if not target_ids:
            defects.append(
                {
                    "id": qid,
                    "question": record.get("question", ""),
                    "rule": "R2",
                    "severity": "blocking",
                    "detail": f"no ingested document matches expected_documents {expected_titles}",
                    "repair": "point the question at a document that exists in the corpus",
                }
            )
            continue

        target_text = normalize(" ".join(doc_text.get(i, "") for i in target_ids))
        misplaced = [k for k in keywords if not keyword_present(k, target_text)]
        if misplaced:
            # Find where the keyword actually lives.
            homes: dict[str, list[str]] = {}
            for keyword in misplaced:
                found = [
                    documents[doc_id].title
                    for doc_id, text in doc_text.items()
                    if keyword_present(keyword, text)
                ]
                homes[keyword] = sorted(found)

            all_home_titles = sorted({t for titles in homes.values() for t in titles})
            defects.append(
                {
                    "id": qid,
                    "question": record.get("question", ""),
                    "rule": "R2",
                    "severity": "repairable",
                    "detail": f"keyword(s) {misplaced} are not in the expected document(s)",
                    "repair": f"set expected_documents to {all_home_titles}" if all_home_titles else "remove the keyword or replace the question",
                    "homes": homes,
                }
            )
            repairs.append(
                {
                    "id": qid,
                    "expected_documents": all_home_titles,
                    "homes": homes,
                }
            )

        # R5 -- every declared alternative must be a legitimate other
        # surface form of the same corpus-grounded fact.
        for canonical, variants in alternatives.items():
            for variant in variants:
                if not variant_is_admissible(canonical, variant, corpus_text):
                    defects.append(
                        {
                            "id": qid,
                            "question": record.get("question", ""),
                            "rule": "R5",
                            "severity": "blocking",
                            "detail": (
                                f"alternative {variant!r} for keyword {canonical!r} is "
                                "neither stated in the corpus nor a script variant of it"
                            ),
                            "repair": "drop the alternative or make the canonical keyword corpus-exact",
                        }
                    )

    blocking = [d for d in defects if d["severity"] == "blocking"]
    repairable = [d for d in defects if d["severity"] == "repairable"]
    lines = [
        "# Benchmark validation",
        "",
        f"corpus: {len(index.documents)} documents, {len(index.chunks)} chunks",
        f"questions checked: {sum(1 for r in records if r.get('answerable', True))} answerable",
        "",
        f"**{len(blocking)} blocking defects, {len(repairable)} repairable mismatches.**",
        "",
        "## Blocking defects (question is not answerable as written)",
        "",
    ]
    for defect in blocking:
        lines.append(f"- **{defect['id']}** — {defect['question']}")
        lines.append(f"  - {defect['detail']}")
    if not blocking:
        lines.append("- none")
    lines += ["", "## Repairable mismatches (right fact, wrong document)", ""]
    for defect in repairable:
        lines.append(f"- **{defect['id']}** — {defect['question']}")
        lines.append(f"  - {defect['detail']}")
        lines.append(f"  - repair: {defect['repair']}")
    if not repairable:
        lines.append("- none")
    lines.append("")

    output_path = ROOT / args.output
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines), encoding="utf-8")

    json_path = ROOT / args.json_output
    json_path.write_text(
        json.dumps(
            {"defects": defects, "repairs": repairs},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print(f"blocking={len(blocking)} repairable={len(repairable)}")
    print(f"wrote {output_path.relative_to(ROOT)} and {json_path.relative_to(ROOT)}")
    return 1 if blocking else 0


if __name__ == "__main__":
    raise SystemExit(main())
