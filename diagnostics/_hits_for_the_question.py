import pathlib, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))
from campus_pu.config import Settings
from campus_pu.corpus.store import IndexStore
from campus_pu.retrieval.hybrid import HybridRetriever
settings = Settings.from_env()
retriever = HybridRetriever(IndexStore(settings).load(), settings)
for q in ("my marks 403", "my marks CSE403", "CSE403 marks"):
    result = retriever.search(q)
    print("=" * 70); print("Q:", q, "| hits:", len(result.hits), "| sufficient:", result.sufficient)
    for hit in result.hits:
        print(f"  {hit.chunk.chunk_id:52} score={getattr(hit, 'score', 0):.3f} {hit.chunk.text[:60]!r}")
