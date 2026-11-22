"""
CAMPUS.PU -- a local, offline, university-specialised AI assistant for
Presidency University, Department of Computer Science and Engineering.

The package is deliberately dependency-light so that it can be installed on a
student laptop (the 8 GB target tier) without a GPU and without a cloud
account.  Every stage that could need a heavy dependency (dense embeddings,
local LLM inference) has a pure-python fallback so the pipeline always runs.

Stages
------
    corpus/     document loading, chunking with provenance, on-disk store
    retrieval/  BM25 (own implementation) + dense vectors + RRF hybrid fusion
    llm/        provider abstraction: Ollama / OpenCode CLI / offline stub
    grounding/  citation enforcement and refusal when the corpus is silent
    eval/       the 160-question benchmark and its metrics
    api/        FastAPI service
"""

__version__ = "0.1.0"

APP_NAME = "CAMPUS.PU"
APP_TAGLINE = "Your university, in your own machine."

__all__ = ["__version__", "APP_NAME", "APP_TAGLINE"]
