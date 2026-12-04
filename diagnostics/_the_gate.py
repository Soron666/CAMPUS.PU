import pathlib, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))
from campus_pu.config import Settings
from campus_pu.corpus.store import IndexStore
from campus_pu.retrieval.hybrid import HybridRetriever
settings = Settings.from_env()
retriever = HybridRetriever(IndexStore(settings).load(), settings)
print("thresholds:", settings.refuse_threshold, settings.refuse_min_lexical, settings.refuse_min_coverage)
for q, gq in (("my marks 403", None), ("my marks 403 CSE403", "my marks CSE403"), ("CSE403 marks", None), ("my mid exam mark in CSE403", None)):
    result = retriever.search(q, gate_query=gq)
    print("=" * 70)
    print("Q:", repr(q), "| gate:", repr(gq))
    print("  sufficient:", result.sufficient, "| reason:", result.reason)
    print("  confidence:", round(result.confidence, 4), "| hits:", len(result.hits))
