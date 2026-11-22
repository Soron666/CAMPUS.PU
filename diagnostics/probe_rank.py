"""How does a picture's reading rank against the official pages?"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from campus_pu.config import Settings  # noqa: E402
from campus_pu.corpus.store import IndexStore  # noqa: E402
from campus_pu.knowledge import list_knowledge, wait_for_reindex  # noqa: E402
from campus_pu.retrieval.hybrid import HybridRetriever  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

settings = Settings.from_env()
wait_for_reindex(300)

items = [i for i in list_knowledge(settings) if i.kind == "image"]
if not items:
    print("no picture reading in the corpus")
    raise SystemExit(0)

item = items[0]
text = item.path.read_text(encoding="utf-8")
print("the reading:")
print("   ", " | ".join(line for line in text.splitlines() if line.strip())[:300])

index = IndexStore(settings).load()
retriever = HybridRetriever(index, settings)

queries = [
    "Deptment Computer Science Engineer Presidencity University",
    "Deptment",
    "CSSE-Lab-41",
    "the text read from the picture",
]
for query in queries:
    result = retriever.search(query)
    print(f"\nquery: {query!r}  sufficient={result.sufficient}")
    for hit in result.hits[:6]:
        chunk = hit.chunk
        name = getattr(chunk, "document", None) or getattr(chunk, "doc_id", "") or ""
        print(
            f"   {hit.score:.4f}  {str(name)[:34]:<36} "
            f"{' '.join(chunk.text.split())[:70]!r}"
        )
