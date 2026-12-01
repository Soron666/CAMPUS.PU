"""Two answers that were wrong in the same conversation.

**"What is my exam syllabus" came back with the record's own gap note.**
The classroom passage was right there -- the teacher's own post about
that very syllabus -- and the fallback quoted *"the exam page of your
SIMS could not be read"* instead of it.  The fallback quoted the first
passage that says what the record does not hold, and it did not notice
that a **different** passage held the answer.

So the two are compared now, and the one that holds more of the
question's *subject* wins.  And the words that are the shape of a
question ("what", "my") no longer count as its subject: a passage that
holds the word "what" holds nothing, and counting it let the gap note
beat the passage that actually answered the question.

**"My CSC 403 result" came back with "your record holds no result for
CSC403".**  The record holds CSE403; the student typed one letter
wrong.  A code that is **one character** out of a code the record holds
is the same course -- the same rule the topic words already follow,
where a misspelling is a misspelling and not a different question.

The closeness is deliberately tight: one character, and only among the
codes the record actually holds.  CSE403 and CSE404 stay two courses.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")

ANSWERER_EDITS: list[tuple[str, str]] = [
    # The words that carry a question's subject.
    (
        """    def _closest_source(self, prepared: PreparedAnswer, sources: list[Any]) -> Any:
        \"\"\"The passage of the student's own record that is about the question.

        A fallback that quotes the wrong page is worse than no fallback:
        \"your schedule says ...\" is an answer to a question about the
        classroom, and the student cannot tell it from an answer.  So the
        passage is chosen by what it holds -- the one whose words are the
        question's words -- and the page that answers it is the one that
        is quoted.

        A question about a service is answered by the passage that holds
        the service's contents -- the messages, not the list of the
        groups they are in -- so that rule is kept as well.
        \"\"\"

        question = str(getattr(prepared, \"question\", \"\") or \"\")
        words = {word for word in re.findall(r\"[a-z0-9']+\", question.lower()) if len(word) > 2}
        best = None
        best_score = -1.0
        for candidate in sources:
            title = str(getattr(candidate, \"title\", \"\") or \"\").lower()
            body = str(getattr(candidate, \"text\") or \"\").lower()
            score = 0.0
            if words:
                shared = sum(1 for word in words if word in body)
                score += shared / float(len(words))
            if \"message\" in title:
                # The contents of a service, not the list of its shelves.
                score += 0.5
            if score > best_score:
                best_score = score
                best = candidate
        return best if best is not None else sources[0]
""",
        """    def _asked_words(self, question: str) -> set[str]:
        \"\"\"The words of a question that carry its **subject**.

        \"What is my exam syllabus\" asks about an exam syllabus.  \"what\"
        and \"my\" are the shape of the question and not its subject, and
        a passage that holds the word \"what\" holds nothing.  Counting
        them let a note about a missing page beat the passage that held
        the answer, because the note began \"What your record could not
        say\".
        \"\"\"

        words: set[str] = set()
        for word in re.findall(r\"[a-z0-9']+\", (question or \"\").lower()):
            word = word.replace(\"'\", \"\")
            if len(word) <= 2:
                continue
            if word in self.QUESTION_WORDS:
                continue
            stem = word[:-1] if word.endswith(\"s\") else word
            if stem in self.QUESTION_WORDS:
                continue
            words.add(word)
        return words

    def _shared_words(self, source: Any, asked: set[str]) -> int:
        \"\"\"How many of the asked words a passage holds.\"\"\"

        body = str(getattr(source, \"text\") or \"\").lower()
        return sum(1 for word in asked if word in body)

    def _closest_source(self, prepared: PreparedAnswer, sources: list[Any]) -> Any:
        \"\"\"The passage of the student's own record that is about the question.

        A fallback that quotes the wrong page is worse than no fallback:
        \"your schedule says ...\" is an answer to a question about the
        classroom, and the student cannot tell it from an answer.  So the
        passage is chosen by what it holds -- the one whose words are the
        question's words -- and the page that answers it is the one that
        is quoted.

        A question about a service is answered by the passage that holds
        the service's contents -- the messages, not the list of the
        groups they are in -- so that rule is kept as well.
        \"\"\"

        question = str(getattr(prepared, \"question\", \"\") or \"\")
        words = self._asked_words(question)
        best = None
        best_score = -1.0
        for candidate in sources:
            title = str(getattr(candidate, \"title\", \"\") or \"\").lower()
            body = str(getattr(candidate, \"text\") or \"\").lower()
            score = 0.0
            if words:
                shared = sum(1 for word in words if word in body)
                score += shared / float(len(words))
            if \"message\" in title:
                # The contents of a service, not the list of its shelves.
                score += 0.5
            if score > best_score:
                best_score = score
                best = candidate
        return best if best is not None else sources[0]
""",
    ),
    # A gap note is not an answer when the answer is right there.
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
        """        # **A gap note is not an answer when the answer is right there.**
        #
        # \"What is my exam syllabus\" came back as the record's own \"the
        # exam page of your SIMS could not be read\" while the classroom
        # passage beside it held the teacher's own post about that very
        # syllabus.  A note about one page missing must not stand in for
        # another page that holds the answer -- so the two are compared,
        # and the one that holds more of the question's subject wins.
        gaps: list[Any] = []
        content: list[Any] = []
        for source in sources:
            body = str(getattr(source, \"text\", \"\") or \"\").strip()
            if not body:
                continue
            if any(marker in body.lower() for marker in self.RECORD_LACKS):
                gaps.append(source)
            else:
                content.append(source)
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
    # The words that are the shape of a question.
    (
        """    #: A passage that says what the record does not hold **is** the
    #: answer to the question: the student is told which record and
    #: which page, and can act on it -- connect the service, or ask the
    #: office that keeps it.
    \"\"\"
""",
        """    #: A passage that says what the record does not hold **is** the
    #: answer to the question: the student is told which record and
    #: which page, and can act on it -- connect the service, or ask the
    #: office that keeps it.
    \"\"\"

    #: The words that are the shape of a question rather than its
    #: subject.  \"What is my exam syllabus\" asks about an exam
    #: syllabus; \"what\" and \"my\" are how the question is shaped, and a
    #: passage that holds the word \"what\" holds nothing.
    QUESTION_WORDS = frozenset(
        {
            \"what\", \"which\", \"when\", \"where\", \"who\", \"whom\", \"whose\",
            \"why\", \"how\", \"my\", \"mine\", \"me\", \"myself\", \"our\", \"ours\",
            \"you\", \"your\", \"yours\", \"please\", \"tell\", \"give\", \"show\",
            \"say\", \"know\", \"have\", \"has\", \"had\", \"was\", \"were\", \"are\",
            \"and\", \"the\", \"for\", \"with\", \"that\", \"this\", \"there\",
            \"from\", \"about\", \"been\", \"being\", \"does\", \"did\", \"can\",
            \"could\", \"will\", \"would\", \"should\",
        }
    )
""",
    ),
]

PERSONAL_EDITS: list[tuple[str, str]] = [
    # One character out of the record's code is the same course.
    (
        """def _course_codes_in(question: str) -> set[str]:
""",
        """def _codes_in_text(text: str) -> list[str]:
    \"\"\"The course codes a piece of text holds, in upper case.\"\"\"

    codes = {match.group(1).upper() for match in _CODE_RE.finditer(text or \"\")}
    codes.update(
        f\"{match.group(1)}{match.group(2)}\"
        for match in _CODE_SPACED_RE.finditer(text or \"\")
    )
    return sorted(codes)


def _one_character_out(wanted: str, available: str) -> bool:
    \"\"\"Are these the same course, with one letter typed wrong?

    \"my CSC 403 result\" is \"my CSE403 result\" with a letter gone
    wrong on a phone keyboard, and the record holds CSE403.  A student
    is not helped by being told their record holds no result for a
    course they are sitting in.

    The closeness is deliberately tight: **one** character, and only
    among the codes the record actually holds.  CSE403 and CSE404 are
    two courses and stay two courses.
    \"\"\"

    if len(wanted) != len(available) or wanted == available:
        return False
    return sum(1 for a, b in zip(wanted, available) if a != b) == 1


def _course_codes_in(question: str) -> set[str]:
""",
    ),
    (
        """        lines = [\"Your SIMS record -- results\"]
        shown = 0
        for fact in facts:
            label = str(getattr(fact, \"label\", \"\") or \"\")
            if not label:
                continue
            if not any(code in label.upper() for code in wanted):
                continue
            lines.append(label)
            shown += 1
        if not shown:
            # No row for that course: say so rather than handing over
            # somebody else's results.
            lines.append(
                \"Your record holds no result for \"
                + \", \".join(sorted(wanted))
                + \".\"
            )
        return \"\\n\".join(lines)
""",
        """        lines = [\"Your SIMS record -- results\"]
        shown = 0
        for fact in facts:
            label = str(getattr(fact, \"label\", \"\") or \"\")
            if not label:
                continue
            if not any(code in label.upper() for code in wanted):
                continue
            lines.append(label)
            shown += 1
        if not shown:
            # The code the student wrote is not the code the record
            # holds, but it is **one letter** out of it -- \"my CSC 403
            # result\" is \"my CSE403 result\" typed on a phone keyboard.
            # So the record's own code is looked for, and the row that
            # holds it is shown.
            near: set[str] = set()
            for fact in facts:
                label = str(getattr(fact, \"label\", \"\") or \"\")
                if not label:
                    continue
                for code in _codes_in_text(label):
                    if any(_one_character_out(written, code) for written in wanted):
                        near.add(code)
            for fact in facts:
                label = str(getattr(fact, \"label\", \"\") or \"\")
                if not label:
                    continue
                if not any(code in label.upper() for code in near):
                    continue
                lines.append(label)
                shown += 1
        if not shown:
            # No row for that course: say so rather than handing over
            # somebody else's results.
            lines.append(
                \"Your record holds no result for \"
                + \", \".join(sorted(wanted))
                + \".\"
            )
        return \"\\n\".join(lines)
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
    ok = True
    ok &= patch(
        ROOT / "campus_pu" / "grounding" / "answerer.py",
        ANSWERER_EDITS,
        "def _asked_words",
    )
    ok &= patch(
        ROOT / "campus_pu" / "personal.py",
        PERSONAL_EDITS,
        "def _one_character_out",
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
