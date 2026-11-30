"""Patch the record fallback so it quotes the right passage.

The model backend failed and the student's own record was quoted
instead -- but the *first* passage was quoted, which for "classroom new"
was the SIMS schedule and not the classroom.  The passage that covers
the question is the one to quote, and the reason the backend failed
belongs in the warning rather than being lost.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")
TARGET = ROOT / "campus_pu" / "grounding" / "answerer.py"

OLD_PICK = '''        source = sources[0]
        # A question about a service is answered by the passage that
        # holds the service's contents -- the messages, not the list of
        # the groups they are in.
        for candidate in sources:
            title = str(getattr(candidate, "title", "") or "").lower()
            if "message" in title:
                source = candidate
                break
'''

NEW_PICK = '''        source = self._closest_source(prepared, sources)
'''

OLD_WARN = '''            warnings=[
                "The model backend failed, so your own record is quoted "
                "instead of an answer written from it."
            ],
'''

NEW_WARN = '''            warnings=[
                "The model backend failed, so your own record is quoted "
                "instead of an answer written from it."
            ]
            + ([f"The model backend failed: {error}"] if error else []),
'''

OLD_SIG = '''    def _record_fallback(self, prepared: PreparedAnswer) -> Answer | None:'''

NEW_SIG = '''    def _record_fallback(
        self, prepared: PreparedAnswer, error: str = ""
    ) -> Answer | None:'''

OLD_CALL = '''            quoted = self._record_fallback(prepared)'''

NEW_CALL = '''            quoted = self._record_fallback(prepared, error)'''

HELPER = '''
    def _closest_source(self, prepared: PreparedAnswer, sources: list[Any]) -> Any:
        """The passage of the student's own record that is about the question.

        A fallback that quotes the wrong page is worse than no fallback:
        "your schedule says ..." is an answer to a question about the
        classroom, and the student cannot tell it from an answer.  So the
        passage is chosen by what it holds -- the one whose words are the
        question's words -- and the page that answers it is the one that
        is quoted.

        A question about a service is answered by the passage that holds
        the service's contents -- the messages, not the list of the
        groups they are in -- so that rule is kept as well.
        """

        question = str(getattr(prepared, "question", "") or "")
        words = {word for word in re.findall(r"[a-z0-9']+", question.lower()) if len(word) > 2}
        best = None
        best_score = -1.0
        for candidate in sources:
            title = str(getattr(candidate, "title", "") or "").lower()
            body = str(getattr(candidate, "text") or "").lower()
            score = 0.0
            if words:
                shared = sum(1 for word in words if word in body)
                score += shared / float(len(words))
            if "message" in title:
                # The contents of a service, not the list of its shelves.
                score += 0.5
            if score > best_score:
                best_score = score
                best = candidate
        return best if best is not None else sources[0]


'''


def main() -> int:
    text = TARGET.read_text(encoding="utf-8")
    if "def _closest_source" in text:
        print("already patched")
        return 0
    for old, new in (
        (OLD_PICK, NEW_PICK),
        (OLD_WARN, NEW_WARN),
        (OLD_SIG, NEW_SIG),
        (OLD_CALL, NEW_CALL),
    ):
        if old not in text:
            print("NOT FOUND:", old.splitlines()[0][:70])
            return 1
        text = text.replace(old, new, 1)
    marker = "    def _record_fallback("
    text = text.replace(marker, HELPER.lstrip("\n") + marker, 1)
    TARGET.write_text(text, encoding="utf-8")
    print("patched")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
