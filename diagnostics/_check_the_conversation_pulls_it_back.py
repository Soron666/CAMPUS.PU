"""Does the conversation block pull the answer back into Bangla?

The replay is wired end to end and the model obeys "Answer in English"
when it is asked alone -- but the replay came back in Bangla.  The one
thing it had that the plain probe did not is the **conversation**: the
thread holds the previous turn, and that turn is a Bangla answer.

This asks the same question with the same English rule, once with no
conversation and once with the Bangla turn in front of it, and prints
what came back both times.
"""

from __future__ import annotations

import pathlib
import sys
import time

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

QUESTION = "আমার পরবর্তী পরীক্ষা কবে?"
BANGLA_ANSWER = "আপনার পরবর্তী পরীক্ষাগুলো হলো [P3]:\n- CSE437, section 19, 8:00 AM - 10:00 AM."


def main() -> int:
    from campus_pu.config import Settings
    from campus_pu.conversation import Conversation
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

    conversation = Conversation()
    conversation.add(QUESTION, BANGLA_ANSWER)

    for label, history in (("with no conversation", None), ("with the Bangla turn", conversation)):
        started = time.perf_counter()
        answer = assistant.ask(QUESTION, language="english", history=history)
        took = time.perf_counter() - started
        text = str(answer.text)
        bangla = any("\u0980" <= ch <= "\u09ff" for ch in text)
        print("=" * 70)
        print(f"{label} ({took:.1f}s) -> in Bangla: {bangla}")
        print(text[:400])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
