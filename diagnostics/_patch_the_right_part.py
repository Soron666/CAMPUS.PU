"""Quote the part of a passage that holds the answer.

"What is my exam syllabus" now finds the right passage -- the model
picks it and the gap note is not quoted -- but the passage was quoted
**from its first thousand two hundred characters**, and the classroom
passage begins with the courses and the deadlines.  The teacher's post
about the exam syllabus sits in the middle of it, past the cut, so
the answer was quoted and the answer was not in it.

A passage is not always short: the classroom holds every course, every
assignment and every post.  So the passage is cut **around the words
the question uses** -- the same window is shown to the model when it
is asked which passage answers the question, so the model sees what
the student will be shown.

And the course the student wrote: "my CSC 403 result" is "my CSE403
result" typed on a phone keyboard.  The record holds CSE403 -- it is
on the register, in the running semester, with no grade written yet --
so the answer names **CSE403** and says that, and the register passage
stops saying that the student does not have a course they are taking.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")
ANSWERER = ROOT / "campus_pu" / "grounding" / "answerer.py"
PERSONAL = ROOT / "campus_pu" / "personal.py"

ANSWERER_EDITS: list[tuple[str, str]] = [
    # The window of a passage that is about the question.
    (
        '''    def _model_picks_the_passage(
''',
        '''    def _excerpt(self, body: str, asked: set[str], limit: int = 1200) -> str:
        """The part of a passage that is about the question.

        A passage is not always short: the classroom holds every
        course, every assignment and every post, and the teacher's post
        about the exam syllabus sits in the middle of it.  The first
        thousand characters are the courses and the deadlines, and the
        answer is nowhere in them -- so the passage is cut around the
        words the question uses.

        The same window is shown to the model when it is asked which
        passage answers the question, so the model sees what the
        student will be shown.
        """

        text = str(body or "")
        if len(text) <= limit:
            return text
        words = asked or set()
        if not words:
            return text[:limit]
        step = max(200, limit // 4)
        best_start = 0
        best_score = -1
        for start in range(0, len(text) - limit + 1, step):
            window = text[start:start + limit].lower()
            score = sum(window.count(word) for word in words)
            if score > best_score:
                best_score = score
                best_start = start
        # The window starts on a line, so a passage is not cut through
        # the middle of one.
        head = text.rfind("\\n", 0, best_start)
        start = head + 1 if head != -1 else best_start
        return text[start:start + limit]

    def _model_picks_the_passage(
''',
    ),
    # The model is shown the same window the student will be shown.
    (
        '''        blocks: list[str] = []
        for source in sources:
            body = str(getattr(source, "text", "") or "").strip()
            if not body:
                continue
            label = str(getattr(source, "label", "") or "")
            title = str(getattr(source, "title", "") or "your record")
            blocks.append(f"[{label}] {title}\\n{body[:1500]}")
''',
        '''        asked = self._asked_words(question)
        blocks: list[str] = []
        for source in sources:
            body = str(getattr(source, "text", "") or "").strip()
            if not body:
                continue
            label = str(getattr(source, "label", "") or "")
            title = str(getattr(source, "title", "") or "your record")
            blocks.append(f"[{label}] {title}\\n{self._excerpt(body, asked, 1500)}")
''',
    ),
    # The quoted passage is the window, not the head of it.
    (
        '''        body = str(getattr(source, "text", "") or "").strip()
        label = getattr(source, "label", "P1")
        title = getattr(source, "title", "") or "your record"
        return Answer(
            question=prepared.question,
            text=f"{title} [{label}]:\\n\\n{body[:1200]}",
''',
        '''        body = str(getattr(source, "text", "") or "").strip()
        label = getattr(source, "label", "P1")
        title = getattr(source, "title", "") or "your record"
        asked = self._asked_words(getattr(prepared, "question", "") or "")
        return Answer(
            question=prepared.question,
            text=f"{title} [{label}]:\\n\\n{self._excerpt(body, asked, 1200)}",
''',
    ),
]

PERSONAL_EDITS: list[tuple[str, str]] = [
    # The results passage is told what the register holds.
    (
        '''    def _results_passage(self, facts: list[Any], question: str = "") -> str:
''',
        '''    def _results_passage(
        self,
        facts: list[Any],
        question: str = "",
        register: list[Any] | None = None,
    ) -> str:
''',
    ),
    # The course the student wrote, named the way the record names it.
    (
        '''        if not shown:
            # No row for that course: say so rather than handing over
            # somebody else's results.
            lines.append(
                "Your record holds no result for "
                + ", ".join(sorted(wanted))
                + "."
            )
        return "\\n".join(lines)
''',
        '''        if not shown:
            # The course the student wrote may be **on the register**
            # and hold no result: a course of the running semester has
            # no grade yet, and the student asking "my CSE403 result"
            # wants to know that -- not to be told about a course they
            # have never taken.
            courses = _parse_register(list(register or []))
            near = [
                course
                for course in courses
                if course.code
                and any(
                    _one_character_out(written, course.code) for written in wanted
                )
            ]
            if near:
                course = near[0]
                lines.append(f"Your record holds no result for {course.code}.")
                if course.semester:
                    lines.append(
                        f"The record shows {course.code} in your register for "
                        f"{course.semester}, and no grade has been recorded for it."
                    )
            else:
                # No row for that course: say so rather than handing
                # over somebody else's results.
                lines.append(
                    "Your record holds no result for "
                    + ", ".join(sorted(wanted))
                    + "."
                )
        return "\\n".join(lines)
''',
    ),
    # The call site passes the register.
    (
        '''            elif topic == "results":
                text = self._results_passage(section, question)
''',
        '''            elif topic == "results":
                text = self._results_passage(
                    section, question, grouped.get("courses") or []
                )
''',
    ),
    # The register passage does not say the student lacks a course they
    # are taking.
    (
        '''                on_register = {code.upper() for code in codes}
                for code, written in _course_codes_as_written(question):
                    if code in on_register:
                        text += (
                            f" The question asks about {written}, and {written} IS on "
                            f"the register."
                        )
                    else:
                        text += (
                            f" The question asks about {written}, and {written} is NOT "
                            f"on the register: the student does not have it."
                        )
''',
        '''                on_register = {code.upper() for code in codes}
                for code, written in _course_codes_as_written(question):
                    if code in on_register:
                        text += (
                            f" The question asks about {written}, and {written} IS on "
                            f"the register."
                        )
                        continue
                    # The code the student wrote is not on the register,
                    # but it is **one letter** out of a code that is:
                    # "my CSC 403 result" is "my CSE403 result" typed on
                    # a phone keyboard, and telling the student they do
                    # not have CSE403 is telling them something false.
                    near = [
                        other
                        for other in sorted(on_register)
                        if _one_character_out(code, other)
                    ]
                    if near:
                        text += (
                            f" The question asks about {written}, which is one letter "
                            f"out of {near[0]}; {near[0]} IS on the register."
                        )
                        continue
                    text += (
                        f" The question asks about {written}, and {written} is NOT "
                        f"on the register: the student does not have it."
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
    ok = patch(ANSWERER, ANSWERER_EDITS, "def _excerpt(")
    if not ok:
        return 1
    ok = patch(PERSONAL, PERSONAL_EDITS, "register: list[Any] | None = None,")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
