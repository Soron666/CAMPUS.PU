"""Does the model obey "Answer in English" when the question was Bangla?

The replay is wired end to end -- the request is recognised, the
previous question is asked again, rule 6 of the system prompt is
replaced -- and the answer still came back in Bangla.  This asks the
model the same question twice: once with the ordinary prompt and once
with the English one, and prints what came back.
"""

from __future__ import annotations

import pathlib
import sys
import time

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

QUESTION = "আমার পরবর্তী পরীক্ষা কবে?"


def main() -> int:
    from campus_pu.config import Settings
    from campus_pu.corpus.store import IndexStore
    from campus_pu import llm_settings
    from campus_pu.grounding.answerer import build_assistant
    from campus_pu.llm.http_providers import GeminiProvider
    from campus_pu.retrieval.hybrid import HybridRetriever

    # The accounts live in one place on the machine now, and the running
    # service reads that place -- so the session is started **there**, or
    # the service is asked as a stranger.
    settings = Settings.from_env()
    key = llm_settings.saved_key(settings)
    if not key:
        print("no key in this install")
        return 1
    llm_settings.apply(settings)
    store = IndexStore(settings)
    retriever = HybridRetriever(store.load(), settings)
    provider = GeminiProvider(model=settings.llm_model, api_key=key)
    assistant = build_assistant(settings, retriever, provider)

    prepared = assistant._prepare(QUESTION, language="english")
    print("the rule in the system prompt:")
    for line in assistant._system_prompt(prepared).splitlines():
        if line.strip().startswith("6."):
            print("   ", line.strip())
    print("the question in the prompt:", QUESTION in prepared.prompt)

    started = time.perf_counter()
    answer = assistant.ask(QUESTION, language="english")
    took = time.perf_counter() - started
    print()
    print(f"the answer ({took:.1f}s):")
    print(str(answer.text)[:700])
    bangla = any("\u0980" <= ch <= "\u09ff" for ch in str(answer.text))
    print()
    print("-> in Bangla:", bangla)
    print("-> refused:", answer.refused)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
