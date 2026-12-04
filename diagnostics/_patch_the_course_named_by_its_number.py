"""A course can be named by its number alone.

The student typed "my marks 403".  The record holds CSE403 and PME403,
and the answer that came back was the whole transcript -- forty-four
courses, none of them the one that was asked about.

"403" is "CSE403" with the letters left off, the way a student types
on a phone.  It is read as a course number **only where the question is
about a result**, because "room 403" is a room, and the number is
matched against the codes the **record** holds -- so a number that is
not a course matches nothing.

When several of the record's courses end with the number, the one of
the **running semester** wins: a student asking "my marks 403" means
the course they are sitting in now, not the one they took last year.

And a course that is on the register and holds no result says so --
"your record shows CSE403 in your register for Fall-26, and no grade
has been recorded for it" -- which is the truth about a mid exam that
was sat this morning.

The file is CRLF, and it stays CRLF.
"""

from __future__ import annotations

import sys
from pathlib import Path

PERSONAL = Path(__file__).resolve().parent.parent / "campus_pu" / "personal.py"


def splice(text: str, old: str, new: str, what: str, eol: str) -> str:
    """Replace one block of the file, once, and say if it was already there."""

    old = old.replace("\n", eol)
    new = new.replace("\n", eol)
    if new in text:
        print(f"  {what}: already done")
        return text
    if old not in text:
        raise SystemExit(f"  {what}: the block to replace was not found")
    print(f"  {what}: patched")
    return text.replace(old, new, 1)


def main() -> int:
    data = PERSONAL.read_bytes()
    text = data.decode("utf-8")
    eol = "\r\n" if "\r\n" in text else "\n"
    print(f"  personal.py is written with {'CRLF' if eol == chr(13) + chr(10) else 'LF'}")

    text = splice(
        text,
        """_CODE_SPACED_RE = re.compile(r"\\b([A-Z]{2,4})[ ](\\d{3})\\b")""",
        """_CODE_SPACED_RE = re.compile(r"\\b([A-Z]{2,4})[ ](\\d{3})\\b")

#: A course number with no letters: "my marks 403".  A student typing on
#: a phone leaves the letters off as often as not, and the number is
#: matched against the codes the **record** holds -- so a number that
#: is not a course (a room, a page) matches nothing.  It is read only
#: where the question is about a result, because "room 403" is a room.
_BARE_CODE_RE = re.compile(r"\\b(\\d{3})\\b")""",
        "the bare course number",
        eol,
    )

    text = splice(
        text,
        """def _course_codes_in(question: str) -> set[str]:""",
        """def _bare_course_numbers(question: str) -> set[str]:
    \"\"\"The course numbers a question writes without their letters.\"\"\"

    return {match.group(1) for match in _BARE_CODE_RE.finditer(question or "")}


def _semester_order(name: str) -> int:
    \"\"\"How late a semester is, so that the running one can be told.

    \"Fall-26\" is later than \"Summer-26\", and \"Summer-26\" is later
    than \"Spring-26\" -- but the words do not sort that way.  The
    number is the year and the season is the part after it: spring
    first, then summer, then fall.
    \"\"\"

    text = str(name or "").strip()
    year = ""
    season = ""
    for index, char in enumerate(text):
        if char.isdigit():
            year = text[index:]
            season = text[:index].strip().upper()
            break
    if not year:
        return 0
    seasons = {"SPRING": 1, "SUMMER": 2, "FALL": 3, "AUTUMN": 3}
    try:
        number = int(year)
    except ValueError:
        return 0
    return number * 10 + seasons.get(season, 0)


def _course_codes_in(question: str) -> set[str]:""",
        "the semester order",
        eol,
    )

    text = splice(
        text,
        """        wanted = _course_codes_in(question)
        if not wanted:
            return sims_api.facts_to_passage(
                facts, heading="Your SIMS record -- results"
            )""",
        """        wanted = _course_codes_in(question)
        if not wanted:
            # "my marks 403" is "my CSE403 marks" with the letters left
            # off.
            wanted = self._the_course_of_a_bare_number(question, facts, register)
        if not wanted:
            return sims_api.facts_to_passage(
                facts, heading="Your SIMS record -- results"
            )""",
        "the results passage reads a bare number",
        eol,
    )

    text = splice(
        text,
        """    def _schedule_passage(
        self, rows: list[Any], facts: list[Any], question: str = ""
    ) -> str:""",
        """    def _the_course_of_a_bare_number(
        self,
        question: str,
        facts: list[Any],
        register: list[Any] | None,
    ) -> set[str]:
        \"\"\"The course a question names by its number alone.

        "my marks 403" is "my CSE403 marks" with the letters left off,
        the way a student types on a phone.  The number is matched
        against the codes the **record** holds, so a number that is not
        a course matches nothing here.

        When several of the record's courses end with the number, the
        one of the **running semester** wins: a student asking "my
        marks 403" means the course they are sitting in now, not the one
        they took last year.  When even that does not tell them apart,
        nothing is narrowed: the whole transcript is better than the
        wrong course.
        \"\"\"

        numbers = _bare_course_numbers(question)
        if not numbers:
            return set()
        courses = _parse_register(list(register or []))
        codes: dict[str, str] = {}
        for fact in facts:
            label = str(getattr(fact, "label", "") or "")
            for code in _codes_in_text(label):
                codes.setdefault(code, "")
        for course in courses:
            if course.code:
                codes.setdefault(course.code, course.semester or "")
        matched = {code for code in codes if code[-3:] in numbers}
        if len(matched) <= 1:
            return matched
        latest = max(
            (_semester_order(codes[code]) for code in matched), default=0
        )
        newest = {
            code for code in matched if _semester_order(codes[code]) == latest
        }
        return newest if len(newest) == 1 else set()

    def _schedule_passage(
        self, rows: list[Any], facts: list[Any], question: str = ""
    ) -> str:""",
        "the course of a bare number",
        eol,
    )

    # A course that is on the register and holds no result says so --
    # and an exact code counts as the course, not only a near miss.
    text = splice(
        text,
        """            near = [
                course
                for course in courses
                if course.code
                and any(
                    _one_character_out(written, course.code) for written in wanted
                )
            ]""",
        """            near = [
                course
                for course in courses
                if course.code
                and any(
                    written == course.code
                    or _one_character_out(written, course.code)
                    for written in wanted
                )
            ]""",
        "the register knows the course exactly",
        eol,
    )

    PERSONAL.write_bytes(text.encode("utf-8"))
    print(f"personal.py written: {PERSONAL}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
