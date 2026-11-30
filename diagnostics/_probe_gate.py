import sys
sys.path.insert(0, ".")
from campus_pu.config import Settings
from campus_pu.corpus.models import Chunk, Document
from campus_pu.corpus.store import CorpusIndex
from campus_pu.retrieval.hybrid import HybridRetriever
from campus_pu.textproc import content_tokens

settings = Settings.from_env()
body = "The library reading room opens at 10 a.m. and closes at 8 p.m."
chunk = Chunk(chunk_id="doc-1#0000", doc_id="doc-1", title="Library hours", text=body,
              ordinal=0, page=1, section="Reading room", tokens=content_tokens(body))
doc = Document(doc_id="doc-1", title="Library hours", path="x", page_count=1)
index = CorpusIndex(documents=[doc], chunks=[chunk], embeddings=None, manifest={})
r = HybridRetriever(index, settings)
for q in ["what time does the library reading room open?", "when is the library open?"]:
    res = r.search(q)
    print(repr(q), "sufficient=", res.sufficient, "conf=", round(res.confidence,3), "lex=", round(res.lexical_confidence,3), "reason=", res.reason, "hits=", len(res.hits))
print("refuse_threshold=", settings.refuse_threshold, "min_coverage=", getattr(settings, "min_coverage", None))
