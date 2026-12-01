"""Say it again in the other language.

The student typed **"Give reply in English"** into CAMPUS.PU and was
answered with *"I could not find that in the Presidency University
documents I have"* -- the one answer that helps nobody.  It was not a
question about the university or about the student: it was a request
for the **last** answer, in the other language.

So it is now what it is:

* **the request is recognised** -- "give reply in English", "answer in
  Bangla", "ইংরেজিতে উত্তর দিন" -- and it is recognised **only** when
  it says nothing else, because a question that merely mentions a
  language ("what does the syllabus say in English?") is a question;
* **the previous question is asked again**, with the answer in the
  language asked for;
* **rule 6 of the system prompt is replaced**, not obeyed: the answer
  is English even though the question was Bangla.  The ordinary prompt
  is not touched -- it stays byte for byte what it was, so the
  measured behaviour of every other question does not move;
* **the refusal follows the language too** -- a refusal in a language
  the student cannot read does not tell them anything.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")
ANSWERER = ROOT / "campus_pu" / "grounding" / "answerer.py"
APP = ROOT / "campus_pu" / "api" / "app.py"

ANSWERER_EDITS: list[tuple[str, str]] = [
    # The prepared answer is told what language the answer has to be in.
    (
        '''    def _prepare(
        self,
        question: str,
        *,
        top_k: int | None = None,
        history: Conversation | None = None,
        personal: Any = None,
    ) -> PreparedAnswer:
        """Retrieve, judge, and build the prompt -- without generating."""
''',
        '''    def _prepare(
        self,
        question: str,
        *,
        top_k: int | None = None,
        history: Conversation | None = None,
        personal: Any = None,
        language: str = "",
    ) -> PreparedAnswer:
        """Retrieve, judge, and build the prompt -- without generating.

        ``language`` is the language the answer has to be in, when the
        student asked for one: "give the reply in English" is the
        previous question asked again, and the answer is English even
        though the question was Bangla.
        """
''',
    ),
    (
        '''            kind=kind,
            service_question=bool(getattr(personal, "service_question", False)),
''',
        '''            kind=kind,
            language=language,
            service_question=bool(getattr(personal, "service_question", False)),
''',
    ),
    # The single-turn path takes the language too.
    (
        '''    def ask(
        self,
        question: str,
        *,
        top_k: int | None = None,
        history: Conversation | None = None,
        personal: Any = None,
    ) -> Answer:
''',
        '''    def ask(
        self,
        question: str,
        *,
        top_k: int | None = None,
        history: Conversation | None = None,
        personal: Any = None,
        language: str = "",
    ) -> Answer:
''',
    ),
    (
        '''        prepared = self._prepare(
            question, top_k=top_k, history=history, personal=personal
        )

        # --- gate 1: is there enough evidence at all? ---
''',
        '''        prepared = self._prepare(
            question,
            top_k=top_k,
            history=history,
            personal=personal,
            language=language,
        )

        # --- gate 1: is there enough evidence at all? ---
''',
    ),
    # The streaming path takes the language too.
    (
        '''    def ask_stream(
        self,
        question: str,
        *,
        top_k: int | None = None,
        history: Conversation | None = None,
        personal: Any = None,
    ) -> Iterator[dict[str, Any]]:
''',
        '''    def ask_stream(
        self,
        question: str,
        *,
        top_k: int | None = None,
        history: Conversation | None = None,
        personal: Any = None,
        language: str = "",
    ) -> Iterator[dict[str, Any]]:
''',
    ),
    (
        '''        prepared = self._prepare(
            question, top_k=top_k, history=history, personal=personal
        )

        # The gate runs before any text is produced, so a refusal arrives
''',
        '''        prepared = self._prepare(
            question,
            top_k=top_k,
            history=history,
            personal=personal,
            language=language,
        )

        # The gate runs before any text is produced, so a refusal arrives
''',
    ),
    # The system prompt answers in the language that was asked for.
    (
        '''        if prepared.web_sources:
            return SYSTEM_PROMPT_EXTERNAL
        return SYSTEM_PROMPT
''',
        '''        language = str(getattr(prepared, "language", "") or "")
        if prepared.web_sources:
            return system_prompt_in(language, SYSTEM_PROMPT_EXTERNAL)
        return system_prompt_in(language, SYSTEM_PROMPT)
''',
    ),
    # The refusal follows the language as well.
    (
        '''        bangla = bilingual.is_bangla_question(getattr(prepared, "question", "") or "")
        if getattr(prepared, "off_topic", False):
''',
        '''        bangla = self._answer_in_bangla(prepared)
        if getattr(prepared, "off_topic", False):
''',
    ),
    (
        '''            bangla = bilingual.is_bangla_question(
                getattr(prepared, "question", "") or ""
            )
''',
        '''            bangla = self._answer_in_bangla(prepared)
''',
    ),
    # The helper that decides.
    (
        '''    def _refusal_text(self, prepared: PreparedAnswer) -> str:
''',
        '''    @staticmethod
    def _answer_in_bangla(prepared: PreparedAnswer) -> bool:
        """Is this answer to be in Bangla?

        The ordinary rule is the question's own language.  The student
        can overrule it -- "give the reply in English" is the previous
        question asked again, and the answer is English even though the
        question was Bangla -- and then the answer, and the refusal
        that stands in for it, are in the language they asked for.
        """

        language = str(getattr(prepared, "language", "") or "").strip().lower()
        if language == "english":
            return False
        if language == "bangla":
            return True
        return bilingual.is_bangla_question(
            getattr(prepared, "question", "") or ""
        )

    def _refusal_text(self, prepared: PreparedAnswer) -> str:
''',
    ),
]

APP_EDITS: list[tuple[str, str]] = [
    # The chat endpoint recognises the request.
    (
        '''        # A lesson is not a question.  "Remember that hw means homework"
        # is answered by remembering it, not by a model.
''',
        '''        # "Give the reply in English" is not a new question: it is the
        # **last** question, asked again in the other language.  It used
        # to be refused with "I could not find that in the Presidency
        # University documents I have" -- the one answer that helps
        # nobody.
        replay = bilingual.replay_language(spoken)
        language = ""
        if replay and conversation.turns:
            previous = conversation.turns[-1].question
            if previous.strip() and previous.strip() != spoken.strip():
                language = replay
                spoken = previous

        # A lesson is not a question.  "Remember that hw means homework"
        # is answered by remembering it, not by a model.
''',
    ),
    (
        '''            for event in assistant.ask_stream(
                spoken,
                top_k=payload.top_k,
                history=conversation,
                personal=personal,
            ):
''',
        '''            for event in assistant.ask_stream(
                spoken,
                top_k=payload.top_k,
                history=conversation,
                personal=personal,
                language=language,
            ):
''',
    ),
    # The thread keeps the question that was asked again.
    (
        '''                    conversation.add(
                        question,
                        str(answer.get("answer", "")),
                        bool(answer.get("refused", False)),
                        list(answer.get("sources") or []),
                    )
''',
        '''                    conversation.add(
                        spoken if language else question,
                        str(answer.get("answer", "")),
                        bool(answer.get("refused", False)),
                        list(answer.get("sources") or []),
                    )
''',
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
    if not patch(ANSWERER, ANSWERER_EDITS, "def _answer_in_bangla("):
        return 1
    return 0 if patch(APP, APP_EDITS, "replay = bilingual.replay_language(spoken)") else 1


if __name__ == "__main__":
    raise SystemExit(main())
