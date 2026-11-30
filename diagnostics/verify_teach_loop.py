"""Prove the teaching loop end to end, against the real corpus.

The claim CAMPUS.PU makes about "learning" is that the student can teach
it something and it will use that material afterwards, with an honest
label saying where it came from.  The unit tests prove the pieces.  This
script proves the loop on the corpus that actually ships:

    1. ask a question the corpus cannot answer   -> the assistant refuses
    2. the student supplies the answer and where it came from
    3. ask the same question again                -> the assistant answers,
       quoting the student's material, and the citation says it is the
       student's material and not an official document

It also checks the other half of the promise: that a supplied document
becomes retrievable, and that the assistant still refuses a question
nobody has taught it.

The script works on a *copy* of the corpus in a temporary directory.  It
must not touch the shipped corpus: the material it teaches the assistant
is a test artefact, and the index it builds uses the hash embedding
backend rather than the real one, so running it in place would leave the
shipped index mislabelled.

Run:
    python diagnostics/verify_teach_loop.py
"""

from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from campus_pu.config import Settings
from campus_pu.corpus.pipeline import build_corpus
from campus_pu.corpus.store import IndexStore
from campus_pu.grounding.answerer import build_assistant
from campus_pu.knowledge import add_correction, add_document, list_knowledge
from campus_pu.llm.provider import ExtractiveProvider
from campus_pu.retrieval.hybrid import HybridRetriever

QUESTION = "What is the CSE laboratory registration code?"
ANSWER = "The CSE laboratory registration code is CSE-LAB-441."

PASS, FAIL = "PASS", "FAIL"
results: list[tuple[str, str, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append((PASS if ok else FAIL, name, detail))
    print(f"  [{PASS if ok else FAIL}] {name}" + (f" -- {detail}" if detail else ""))


def assistant_for(settings):
    index = IndexStore(settings).load()
    retriever = HybridRetriever(index, settings)
    return build_assistant(settings, retriever, ExtractiveProvider())


def main() -> int:
    source_corpus = Path(Settings.from_env().corpus_dir)

    workspace = Path(tempfile.mkdtemp(prefix="campuspu-teach-"))
    try:
        corpus = workspace / "corpus"
        shutil.copytree(source_corpus, corpus)

        settings = Settings.from_env(root=workspace)
        settings.embedding_backend = "hash"
        settings.llm_provider = "extractive"

        print("=" * 74)
        print("CAMPUS.PU -- teaching loop, end to end")
        print(f"(working on a copy of {source_corpus})")
        print("=" * 74)

        # 1. The corpus does not know this.
        build_corpus(settings)
        assistant = assistant_for(settings)
        before = assistant.ask(QUESTION)
        check(
            "the assistant refuses a question nobody has taught it",
            before.refused,
            f"refusal_reason={before.refusal_reason}",
        )

        # 2. The student supplies the answer.
        item = add_correction(
            settings,
            question=QUESTION,
            correct_answer=ANSWER,
            source="the notice on the CSE laboratory door",
            supplied_by="Soron",
        )
        check("the correction is written to disk", item.path.exists(), str(item.path))
        check(
            "the correction is labelled as the student's",
            item.authority == "student correction",
            f"authority={item.authority}",
        )

        # 3. The assistant uses it.
        build_corpus(settings)
        assistant = assistant_for(settings)
        after = assistant.ask(QUESTION)

        check(
            "the assistant now answers instead of refusing",
            not after.refused,
            after.refusal_reason,
        )
        check("the answer contains the supplied fact", "CSE-LAB-441" in after.text, after.text[:160])
        check("the answer is cited", bool(after.sources), f"{len(after.sources)} source(s)")
        authorities = {str(s.get("authority", "")).lower() for s in after.sources}
        check(
            "the citation says the material is the student's, not official",
            "student correction" in authorities or "supplied" in authorities,
            f"authorities={authorities}",
        )
        check(
            "the citation names where the answer came from",
            any(
                "notice on the CSE laboratory door" in str(s.get("url", ""))
                or "Correction" in str(s.get("document", ""))
                for s in after.sources
            ),
            "; ".join(str(s.get("locator", "")) for s in after.sources),
        )

        # 4. A supplied document also becomes retrievable.
        note = workspace / "cse-lab-note.txt"
        note.write_text(
            "The CSE laboratory registration code is CSE-LAB-441, printed on the "
            "notice beside the laboratory door on the third floor.",
            encoding="utf-8",
        )
        add_document(
            settings,
            note,
            title="CSE laboratory notice",
            source="a photograph of the notice on the laboratory door",
            supplied_by="Soron",
        )
        build_corpus(settings)
        assistant = assistant_for(settings)
        after_document = assistant.ask(QUESTION)
        check(
            "a supplied document also becomes retrievable",
            "CSE-LAB-441" in after_document.text,
            after_document.text[:160],
        )

        # 5. The assistant still refuses what it has not been told.
        unknown = assistant.ask("What is the wifi password of the campus library?")
        check(
            "the assistant still refuses an unrelated question",
            unknown.refused,
            f"refusal_reason={unknown.refusal_reason}",
        )

        # 6. Everything taught is listed, with its provenance.
        #
        # The count is not the point: the corpus may already hold
        # documents the student taught it earlier -- the bundle ships
        # the corpus the student actually uses, uploads and all -- and
        # a check that says "exactly two items" is a check that fails
        # for a corpus that grew.  What has to be true is that the two
        # things taught here are listed, and that nothing in the list
        # is claimed to be the university's own.
        taught = list_knowledge(settings)
        listed = {(entry.kind, entry.authority) for entry in taught}
        check(
            "everything taught is listed with its provenance",
            ("correction", "student correction") in listed
            and ("document", "supplied") in listed
            and all(not entry.is_official for entry in taught),
            f"{len(taught)} item(s): " + ", ".join(f"{e.kind}/{e.authority}" for e in taught),
        )

        print()
        print("=" * 74)
        failed = [r for r in results if r[0] == FAIL]
        print(f"{len(results) - len(failed)}/{len(results)} checks passed")
        for _, name, detail in failed:
            print(f"  FAILED: {name} -- {detail}")
        print("=" * 74)
        return 1 if failed else 0
    finally:
        shutil.rmtree(workspace, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
