"""Use the model to match the question with the answer.

"What is my exam syllabus" came back as the record's own *"the exam
page of your SIMS could not be read"* while the classroom passage beside
it held the teacher's own post about that very syllabus.  Three things
were wrong, and all three are about who does the matching.

**The model was never asked a second time.**  There was already a
rescue -- the same passages, the same question, and a paragraph that
points at them -- but it only ever rescued **corpus** questions.  A
question the student's own record answers was never rescued, so the
model's "I could not find that in your own record" was the end of it,
and the fallback quoted the note.  The rescue now fires for the
record as well, and only when a passage holds something rather than
merely saying what is missing.

**The model was never told what a gap note is.**  The passage called
"What your record could not say" is a note about one page, and it
reads like the whole record.  The second attempt is told so.

**The fallback chose the passage by counting words.**  "What" and "my"
are the shape of a question and not its subject, and a note that
begins "What your record could not say" shared them with every
question.  The **model is asked which passage answers the question**
now -- "answer with the label and nothing else" -- and the word
count is what is left when the model cannot be reached.

And a code one letter out of the record's own code is the same course:
"my CSC 403 result" is "my CSE403 result" typed on a phone keyboard.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")
ANSWERER = ROOT / "campus_pu" / "grounding" / "answerer.py"

EDITS: list[tuple[str, str]] = [
    # The paragraph that tells the model what a gap note is.
    (
        '''RESCUE_INSTRUCTION = (
''',
        '''#: The paragraph that is added to the second attempt when the
#: student's own record is what is in front of the model.  A passage
#: that says what the record does **not** hold is not the whole
#: record, and the model read one such passage and answered the student
#: with it: "what is my exam syllabus" came back as "the exam page of
#: your SIMS could not be read", while the classroom passage beside it
#: held the teacher's own post about that very syllabus.
RESCUE_RECORD_NOTE = (
    "\\n\\nONE OF THESE PASSAGES IS A NOTE ABOUT WHAT THE RECORD DOES NOT "
    "HOLD:\\n"
    "A passage that says a page could not be read is **not** the answer "
    "to the question, and it does not mean the record holds nothing "
    "about it.  Another passage may hold the answer, and that is the "
    "one to answer from.  If none of the passages answers the question, "
    "say so plainly.\\n"
)

RESCUE_INSTRUCTION = (
''',
    ),
    # The rescue fires for the student's own record as well.
    (
        '''        if not prepared.search.sufficient:
            return False
        if not any(
            str(payload.get("authority", "")).lower() in OFFICIAL_AUTHORITIES
            or str(payload.get("authority", "")).lower() in SUPPLIED_AUTHORITIES
            for payload in prepared.source_payloads
        ):
            return False
        if answer.error:
            return False
        return True
''',
        '''        # **The student's own record is rescued too.**  It was not,
        # and that is where "what is my exam syllabus" died: the model
        # said it could not find the syllabus, the classroom passage
        # beside it held the teacher's own post about that very
        # syllabus, and the model was never asked again.
        #
        # It is rescued only when a passage holds **something**.  A
        # question whose passages are all notes about what is missing
        # has nothing to rescue, and the honest refusal is the right
        # one.
        if prepared.personal_sufficient and prepared.personal_sources:
            if not any(
                not self._is_a_gap_note(source)
                for source in prepared.personal_sources
            ):
                return False
            return not answer.error
        if not prepared.search.sufficient:
            return False
        if not any(
            str(payload.get("authority", "")).lower() in OFFICIAL_AUTHORITIES
            or str(payload.get("authority", "")).lower() in SUPPLIED_AUTHORITIES
            for payload in prepared.source_payloads
        ):
            return False
        if answer.error:
            return False
        return True
''',
    ),
    # The second attempt is told what a gap note is.
    (
        '''        result = self.provider.generate(
            prepared.prompt + RESCUE_INSTRUCTION + named,
            system=self._system_prompt(prepared),
            temperature=self.settings.llm_temperature,
            max_tokens=self.settings.llm_max_tokens,
        )
''',
        '''        extra = RESCUE_INSTRUCTION + named
        if prepared.personal_sources:
            extra += RESCUE_RECORD_NOTE

        result = self.provider.generate(
            prepared.prompt + extra,
            system=self._system_prompt(prepared),
            temperature=self.settings.llm_temperature,
            max_tokens=self.settings.llm_max_tokens,
        )
''',
    ),
    # A gap note, and the words that carry a question's subject.
    (
        '''    def _record_lacks_passage(self, prepared: PreparedAnswer) -> str:
''',
        '''    #: The words that are the shape of a question rather than its
    #: subject.  "What is my exam syllabus" asks about an exam
    #: syllabus; "what" and "my" are how the question is shaped, and a
    #: passage that holds the word "what" holds nothing.  Counting them
    #: let a note that begins "What your record could not say" beat the
    #: passage that actually answered the question.
    QUESTION_WORDS = frozenset(
        {
            "what", "which", "when", "where", "who", "whom", "whose",
            "why", "how", "my", "mine", "me", "myself", "our", "ours",
            "you", "your", "yours", "please", "tell", "give", "show",
            "say", "know", "have", "has", "had", "was", "were", "are",
            "and", "the", "for", "with", "that", "this", "there",
            "from", "about", "been", "being", "does", "did", "can",
            "could", "will", "would", "should",
        }
    )

    def _is_a_gap_note(self, source: Any) -> bool:
        """Does this passage only say what the record does not hold?"""

        body = str(getattr(source, "text", "") or "").lower()
        if not body.strip():
            return False
        return any(marker in body for marker in self.RECORD_LACKS)

    def _asked_words(self, question: str) -> set[str]:
        """The words of a question that carry its **subject**."""

        words: set[str] = set()
        for word in re.findall(r"[a-z0-9']+", (question or "").lower()):
            word = word.replace("'", "")
            if len(word) <= 2:
                continue
            if word in self.QUESTION_WORDS:
                continue
            stem = word[:-1] if word.endswith("s") else word
            if stem in self.QUESTION_WORDS:
                continue
            words.add(word)
        return words

    def _shared_words(self, source: Any, asked: set[str]) -> int:
        """How many of the asked words a passage holds."""

        body = str(getattr(source, "text") or "").lower()
        return sum(1 for word in asked if word in body)

    def _record_lacks_passage(self, prepared: PreparedAnswer) -> str:
''',
    ),
    # The model is asked which passage answers the question.
    (
        '''    def _record_lacks_fallback(self, prepared: PreparedAnswer) -> Answer | None:
''',
        '''    def _model_picks_the_passage(
        self, prepared: PreparedAnswer, sources: list[Any]
    ) -> Any | None:
        """Ask the model which passage answers the question.

        The word-overlap is a guess: it counts the words the question
        and the passage share, and a note that begins "What your record
        could not say" shared them with almost any question.  The model
        is the one that understands what a question is asking for, so
        it is asked -- "which of these passages answers the question?"
        -- and it answers with a label and nothing else.

        It is asked only when the model did not answer the question in
        the first place, so this is a second chance and not a second
        opinion, and it is asked only about the student's own record,
        which is the one place a passage can be quoted instead of an
        answer.
        """

        if not sources:
            return None
        question = str(getattr(prepared, "question", "") or "")
        blocks: list[str] = []
        for source in sources:
            body = str(getattr(source, "text", "") or "").strip()
            if not body:
                continue
            label = str(getattr(source, "label", "") or "")
            title = str(getattr(source, "title", "") or "your record")
            blocks.append(f"[{label}] {title}\\n{body[:1500]}")
        if not blocks:
            return None
        prompt = (
            "These are passages from one student's own university record.\\n\\n"
            + "\\n\\n".join(blocks)
            + f"\\n\\nThe student's question: {question}\\n\\n"
            "Which passage above answers the question? Answer with that "
            "passage's label and nothing else -- for example 'P3'.\\n"
            "A passage that says what the record does **not** hold is not "
            "the answer. If none of them answers the question, answer "
            "'none'."
        )
        try:
            result = self.provider.generate(
                prompt,
                system=(
                    "You match a question to the passage that answers it. "
                    "You answer with a label and nothing else."
                ),
                temperature=0.0,
                max_tokens=40,
            )
        except Exception:  # noqa: BLE001 - a model that cannot be asked cannot answer
            return None
        if not getattr(result, "ok", False):
            return None
        text = str(getattr(result, "text", "") or "").strip()
        match = re.search(r"\\b(P\\d{1,2})\\b", text)
        if not match:
            return None
        label = match.group(1)
        for source in sources:
            if str(getattr(source, "label", "") or "") == label:
                return source
        return None

    def _record_lacks_fallback(self, prepared: PreparedAnswer) -> Answer | None:
''',
    ),
    # The fallback: the model chooses, then the words, then the gap note.
    (
        """        for source in sources:
            body = str(getattr(source, \"text\", \"\") or \"\").strip()
            if not body:
                continue
            if not any(marker in body.lower() for marker in self.RECORD_LACKS):
                continue
            label = getattr(source, \"label\", \"P1\")
            title = getattr(source, \"title\", \"\") or \"your record\"
            return Answer(
                question=prepared.question,
                text=f\"{title} [{label}]:\\n\\n{body[:1200]}\",
                refused=False,
                refusal_reason=\"\",
                confidence=prepared.search.confidence,
                sources=prepared.source_payloads,
                retrieved_documents=prepared.retrieved_documents,
                retrieved_texts=prepared.retrieved_texts,
                retrieved_chunk_ids=prepared.retrieved_chunk_ids,
                retrieval=prepared.search.to_dict(),
                provider=self.provider.name,
                model=getattr(self.provider, \"model\", \"\"),
                warnings=[
                    \"The model did not answer, so the record's own statement \"
                    \"about what it does not hold is quoted instead.\"
                ],
                follow_up=prepared.follow_up,
                context_used=prepared.context_used,
                personal=True,
                personal_notes=prepared.personal_notes,
                personal_question=prepared.personal_question,
                signed_out=prepared.signed_out,
            web_remembered=prepared.web_remembered,
            )
        return None
""",
        """        # **The model is asked which passage answers the question.**
        chosen = self._model_picks_the_passage(prepared, sources)
        if chosen is not None and not self._is_a_gap_note(chosen):
            return self._quoted_passage(
                prepared,
                chosen,
                \"The model did not answer, so the passage it chose as the \"
                \"answer is quoted instead.\",
            )

        # **A gap note is not an answer when the answer is right there.**
        #
        # \"What is my exam syllabus\" came back as the record's own \"the
        # exam page of your SIMS could not be read\" while the classroom
        # passage beside it held the teacher's own post about that very
        # syllabus.  A note about one page missing must not stand in for
        # another page that holds the answer -- so the two are compared,
        # and the one that holds more of the question's subject wins.
        gaps = [source for source in sources if self._is_a_gap_note(source)]
        content = [source for source in sources if not self._is_a_gap_note(source)]
        if content and gaps:
            asked = self._asked_words(getattr(prepared, \"question\", \"\") or \"\")
            holding = self._closest_source(prepared, content)
            lacking = self._closest_source(prepared, gaps)
            if self._shared_words(holding, asked) > self._shared_words(lacking, asked):
                return self._quoted_passage(
                    prepared,
                    holding,
                    \"The model did not answer, so the passage that holds the \"
                    \"answer is quoted instead.\",
                )

        for source in gaps:
            return self._quoted_passage(
                prepared,
                source,
                \"The model did not answer, so the record's own statement \"
                \"about what it does not hold is quoted instead.\",
            )
        return None

    def _quoted_passage(self, prepared: PreparedAnswer, source: Any, warning: str) -> Answer:
        \"\"\"One passage of the student's own record, quoted as the answer.\"\"\"

        body = str(getattr(source, \"text\", \"\") or \"\").strip()
        label = getattr(source, \"label\", \"P1\")
        title = getattr(source, \"title\", \"\") or \"your record\"
        return Answer(
            question=prepared.question,
            text=f\"{title} [{label}]:\\n\\n{body[:1200]}\",
            refused=False,
            refusal_reason=\"\",
            confidence=prepared.search.confidence,
            sources=prepared.source_payloads,
            retrieved_documents=prepared.retrieved_documents,
            retrieved_texts=prepared.retrieved_texts,
            retrieved_chunk_ids=prepared.retrieved_chunk_ids,
            retrieval=prepared.search.to_dict(),
            provider=self.provider.name,
            model=getattr(self.provider, \"model\", \"\"),
            warnings=[warning],
            follow_up=prepared.follow_up,
            context_used=prepared.context_used,
            personal=True,
            personal_notes=prepared.personal_notes,
            personal_question=prepared.personal_question,
            signed_out=prepared.signed_out,
            web_remembered=prepared.web_remembered,
        )
""",
    ),
]


def patch(path: pathlib.Path, edits: list[tuple[str, str]], marker: str) -> bool:
    """Apply the edits to one file, keeping the endings it already had."""
    raw = path.read_bytes()
    crlf = raw.count(b"\r\n") > raw.count(b"\n") / 2
    text = raw.decode("utf-8").replace("\r\n", "\n")
    if marker in text:
        print(f"{path.name}: already patched")
        return False
    for old, new in edits:
        if old not in text:
            print(f"{path.name}: NOT FOUND -- {old.splitlines()[0][:70]}")
            return False
        text = text.replace(old, new, 1)
    out = text.replace("\n", "\r\n") if crlf else text
    path.write_bytes(out.encode("utf-8"))
    print(f"{path.name}: patched ({len(edits)} edits)")
    return True


def main() -> int:
    ok = patch(ANSWERER, EDITS, "def _model_picks_the_passage")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
