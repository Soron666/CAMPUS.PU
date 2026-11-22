"""Show why a question was refused, term by term.

The extractive provider quotes a sentence only if the sentence contains a
*specific* term of the question -- a term that appears in at most one of
the retrieved passages.  When the passages change, that set changes with
them, and a question that used to be answered can start being refused.

This prints the passages, the term frequencies, the specific set and the
sentences that were eligible, so the decision can be read rather than
guessed at.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from campus_pu.config import Settings  # noqa: E402
from campus_pu.corpus.store import IndexStore  # noqa: E402
from campus_pu.grounding.answerer import build_assistant  # noqa: E402
from campus_pu.llm.provider import (  # noqa: E402
    _is_question_echo,
    build_provider,
    content_tokens,
    sentences,
)
from campus_pu.retrieval.hybrid import HybridRetriever  # noqa: E402
from campus_pu.textproc import tokenize  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def main() -> int:
    question = sys.argv[1] if len(sys.argv) > 1 else (
        "What is the emergency contact number of the medical centre?"
    )
    top_k = int(sys.argv[2]) if len(sys.argv) > 2 else 6

    settings = Settings()
    store = IndexStore(settings)
    index = store.load()
    retriever = HybridRetriever(index, settings)
    if "--extractive" in sys.argv:
        from campus_pu.llm.provider import ExtractiveProvider

        provider = ExtractiveProvider()
    else:
        provider = build_provider(settings)
    assistant = build_assistant(settings, retriever, provider)
    result = assistant.ask(question)

    print(f"question   : {question}")
    print(f"provider   : {result.provider} / {result.model}")
    print(f"refused    : {result.refused}")
    print(f"reason     : {getattr(result, 'refusal_reason', '')}")
    print(f"answer     : {(result.text or '')[:300]}")
    print()

    hits = result.sources or []
    print(f"{len(hits)} passages retrieved")
    bodies = []
    for hit in hits:
        chunk = getattr(hit, "chunk", None)
        text = getattr(chunk, "text", "") if chunk is not None else str(hit)
        label = getattr(hit, "label", "S?")
        print(f"  [{label}] {getattr(chunk, 'chunk_id', '')}")
        print(f"      {text[:220]}")
        bodies.append((label, text))
    print()

    query_tokens = set(content_tokens(question))
    print(f"question tokens : {sorted(query_tokens)}")

    frequency: dict[str, int] = {}
    for _, body in bodies:
        for token in set(tokenize(body)):
            frequency[token] = frequency.get(token, 0) + 1
    specific = {t for t in query_tokens if frequency.get(t, 0) <= 1}
    print(f"term frequency : " + ", ".join(
        f"{token}={frequency.get(token, 0)}" for token in sorted(query_tokens)
    ))
    print(f"specific terms : {sorted(specific) or '(none)'}")
    print()

    for label, body in bodies:
        best = ("", 0.0)
        eligible = 0
        for sentence in sentences(body):
            tokens = set(tokenize(sentence))
            if not tokens:
                continue
            if specific and not (specific & tokens):
                continue
            if _is_question_echo(sentence, query_tokens):
                continue
            eligible += 1
            overlap = len(query_tokens & tokens) / len(query_tokens)
            if overlap > best[1]:
                best = (sentence.strip(), overlap)
        print(f"  {label}: {eligible} eligible sentence(s), best overlap {best[1]:.2f}")
        if best[0]:
            print(f"      {best[0][:200]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
