"""Which passage does the model choose, for a Bangla question?

The replay of a Bangla answer in English came back refused, and the
refusal came after the model had declined and the passage-picker had
not chosen anything.  This asks the picker directly, with the real
passages and the real question, and prints what the model said.
"""

from __future__ import annotations

import pathlib
import sys

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

QUESTION = "আমার পরবর্তী পরীক্ষা কবে?"


def main() -> int:
    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings
    from campus_pu.corpus.store import IndexStore
    from campus_pu import llm_settings
    from campus_pu.grounding.answerer import build_assistant
    from campus_pu.llm.http_providers import GeminiProvider
    from campus_pu.personal import PersonalResolver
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

    accounts = AccountStore(
        pathlib.Path(settings.accounts_db),
        master_key=pathlib.Path(settings.accounts_key),
    )
    user = accounts.list_users()[0]
    resolver = PersonalResolver(account_store=store and accounts, user=user)
    context = resolver.collect(QUESTION)
    accounts.close()

    prepared = assistant._prepare(QUESTION, language="english", personal=context)
    out: list[str] = []
    out.append("the passages:")
    for source in prepared.personal_sources:
        out.append(f"  {source.label} | {source.title}")
    out.append("")
    out.append("the model is asked:")
    chosen = assistant._model_picks_the_passage(prepared, list(prepared.personal_sources))
    out.append(f"  chosen: {chosen.label if chosen else None}")
    out.append("")
    out.append("the asked words: " + ", ".join(sorted(assistant._asked_words(QUESTION, prepared.groups))))
    out.append("the groups: " + repr(prepared.groups))
    out.append("")
    for source in prepared.personal_sources:
        out.append(f"  {source.label} is a gap note: {assistant._is_a_gap_note(source)}")
        out.append(f"     shared words: {assistant._shared_words(source, assistant._asked_words(QUESTION, prepared.groups))}")

    # What the model actually says, asked the same way.
    asked = assistant._asked_words(QUESTION, prepared.groups)
    blocks: list[str] = []
    for source in prepared.personal_sources:
        body = str(getattr(source, "text", "") or "").strip()
        if not body:
            continue
        label = str(getattr(source, "label", "") or "")
        title = str(getattr(source, "title", "") or "your record")
        blocks.append(f"[{label}] {title}\n{assistant._excerpt(body, asked, 1500)}")
    prompt = (
        "These are passages from one student's own university record.\n\n"
        + "\n\n".join(blocks)
        + f"\n\nThe student's question: {QUESTION}\n\n"
        "Which passage above answers the question? Answer with that passage's "
        "label and nothing else -- for example 'P3'.\n"
        "A passage that says what the record does **not** hold is not the answer"
        + (f": {assistant._gap_labels(list(prepared.personal_sources))}." if assistant._gap_labels(list(prepared.personal_sources)) else ".")
        + "\nIf none of them answers the question, answer 'none'."
    )
    result = provider.generate(
        prompt,
        system="You match a question to the passage that answers it. "
        "You answer with a label and nothing else.",
        temperature=0.0,
        max_tokens=40,
    )
    out.append("")
    out.append("the model says: " + repr(str(getattr(result, "text", ""))))
    out.append("the whole prompt:")
    out.append(prompt)
    path = pathlib.Path(__file__).with_name("_the_picker_said.txt")
    path.write_text("\n".join(out), encoding="utf-8")
    print("written:", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
