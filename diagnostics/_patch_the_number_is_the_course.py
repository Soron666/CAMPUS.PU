"""A number is a course, and the student's own row is found by their id.

The student asked "my marks 403" and the answer was the register:
"CSE401, CSE402, CSE403, ...".  The number was never turned into the
course it names, the corpus was never searched for "CSE403", and the
teacher's sheet -- which holds the student's own row and the mark of 25
in it -- was never reached.

So this patches two files:

**personal.py**

* the record knows the student's own id (the university's address for a
  student is their id), so that a marks sheet -- which holds a row for
  everybody in the class -- can be joined to the one row that is the
  student's;
* the course a question names by its number alone is found in one
  place, and the record says **where** the grade is missing: "your SIMS
  transcript holds no grade" is not "you have no mark".

**answerer.py**

* the search is widened with the code the register gives for a bare
  number, and the gate is asked about the question with the number
  **written as the course** -- the student said "403" and the corpus
  writes "CSE403";
* the student's own row is found in their own documents by their id,
  and the row that stops early is dropped: a row that ends before the
  mark is the same row before it was filled in.

Usage:
    python diagnostics/_patch_the_number_is_the_course.py
"""

from __future__ import annotations

import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = pathlib.Path(__file__).resolve().parents[1]


def splice(path: pathlib.Path, old: str, new: str, marker: str) -> None:
    """Put ``new`` in place of ``old``, keeping the file's own line endings.

    The file is read as bytes and written as bytes: a text read and a
    text write would turn a CRLF file into an LF one, and this project
    keeps each file's endings as they are.
    """

    raw = path.read_bytes()
    eol = b"\r\n" if b"\r\n" in raw else b"\n"
    old_bytes = old.replace("\n", eol.decode()).encode("utf-8")
    new_bytes = new.replace("\n", eol.decode()).encode("utf-8")
    if old_bytes not in raw:
        if new_bytes in raw:
            print(f"  already done: {path.name} ({marker})")
            return
        raise SystemExit(f"the text to replace is not in {path.name} ({marker})")
    if raw.count(old_bytes) > 1:
        raise SystemExit(f"the text to replace is not unique in {path.name} ({marker})")
    path.write_bytes(raw.replace(old_bytes, new_bytes, 1))
    print(f"  patched: {path.name} ({marker})")


def main() -> int:
    personal = ROOT / "campus_pu" / "personal.py"
    answerer = ROOT / "campus_pu" / "grounding" / "answerer.py"

    # -- personal.py: the record knows the student's own id --------------
    splice(
        personal,
        """    register: list[RegisteredCourse] = field(default_factory=list)
    #: The student's own class schedule, read from SIMS, as schedule""",
        """    register: list[RegisteredCourse] = field(default_factory=list)
    #: The student's own id, when the account's address carries it.  The
    #: university gives a student an address that is their id, and the
    #: teacher's marks sheet prints that id beside every student's row
    #: -- so it is what says which row of a sheet is the student's own.
    student_id: str = ""
    #: The student's own class schedule, read from SIMS, as schedule""",
        "the context knows the id",
    )

    splice(
        personal,
        "from typing import Any, Callable",
        "from typing import Any, Callable, Iterable",
        "the import of Iterable",
    )

    splice(
        personal,
        '''def _bare_course_numbers(question: str) -> set[str]:
    """The course numbers a question writes without their letters."""

    return {match.group(1) for match in _BARE_CODE_RE.finditer(question or "")}
''',
        '''def _bare_course_numbers(question: str) -> set[str]:
    """The course numbers a question writes without their letters."""

    return {match.group(1) for match in _BARE_CODE_RE.finditer(question or "")}


def _student_id_of(email: str) -> str:
    """The student's own id, when the account's address carries it.

    The university gives a student an address that is their id:
    "241337037@student.presidency.edu.bd".  So the number in front of
    the @ is the id the record prints -- and the teacher's marks sheet
    prints it too, beside every student's row.  That is what says which
    row of a sheet is this student's own.

    An address that carries no number carries no id, and then the row
    cannot be found this way: a member of the staff has an address as
    well, and it must not be read as somebody's id.
    """

    local = str(email or "").split("@", 1)[0].strip()
    return local if local.isdigit() and 6 <= len(local) <= 12 else ""


def the_course_of_a_bare_number(
    question: str, courses: Iterable[tuple[str, str]]
) -> str:
    """The course a question names by its number alone.

    "my marks 403" is "my CSE403 marks" with the letters left off, the
    way a student types on a phone.  The number is matched against the
    codes the **record** holds, so a number that is not a course
    matches nothing here.

    When several of the record's courses end with the number, the one
    of the **running semester** wins: a student asking "my marks 403"
    means the course they are sitting in now, not the one they took
    last year.  When even that does not tell them apart, nothing is
    narrowed: the whole transcript is better than the wrong course.

    The courses are given as (code, semester) pairs, because the two
    callers hold them differently: the record has the transcript and the
    register, and the answerer has only the register.
    """

    numbers = _bare_course_numbers(question)
    if not numbers:
        return ""
    codes: dict[str, str] = {}
    for code, semester in courses:
        code = str(code or "").strip().upper()
        if code:
            codes.setdefault(code, str(semester or ""))
    matched = {code for code in codes if code[-3:] in numbers}
    if len(matched) <= 1:
        return next(iter(matched), "")
    latest = max((_semester_order(codes[code]) for code in matched), default=0)
    newest = {code for code in matched if _semester_order(codes[code]) == latest}
    return next(iter(newest)) if len(newest) == 1 else ""


def with_the_course_named(question: str, code: str) -> str:
    """The question with the number written as the course it names.

    "my marks 403" is "my marks CSE403": the register says which course
    the number is, and the corpus writes the course that way.  So the
    gate is asked about the question as the corpus writes it, and not
    about a word the corpus never uses -- "403" is not a word in a
    sheet that says "CSE403-17" on every row.

    Only the number the course was matched by is written out.  A
    question that holds another number -- "my marks 403 in room 701" --
    keeps that number as it is.
    """

    if not code:
        return question
    number = code[-3:]
    return re.sub(rf"\\b{number}\\b", code, question or "")
''',
        "the id and the bare number",
    )

    splice(
        personal,
        """        context.personal_question = _is_personal(question)
        topics = detect_topics(question)""",
        """        context.personal_question = _is_personal(question)
        # The student's own id, when the account's address carries it.
        # A marks sheet holds a row for every student of the class, and
        # this is what says which of those rows is the student's.
        context.student_id = _student_id_of(getattr(self.user, "email", ""))
        topics = detect_topics(question)""",
        "the collect reads the id",
    )

    # -- personal.py: one rule for the bare number ------------------------
    splice(
        personal,
        """        numbers = _bare_course_numbers(question)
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
        return newest if len(newest) == 1 else set()""",
        """        codes: dict[str, str] = {}
        for fact in facts:
            label = str(getattr(fact, "label", "") or "")
            for code in _codes_in_text(label):
                codes.setdefault(code, "")
        for course in _parse_register(list(register or [])):
            if course.code:
                codes.setdefault(course.code, course.semester or "")
        code = the_course_of_a_bare_number(question, codes.items())
        return {code} if code else set()""",
        "the method uses the one rule",
    )

    # -- personal.py: say where the grade is missing -----------------------
    splice(
        personal,
        """            if near:
                course = near[0]
                lines.append(f"Your record holds no result for {course.code}.")
                if course.semester:
                    lines.append(
                        f"The record shows {course.code} in your register for "
                        f"{course.semester}, and no grade has been recorded for it."
                    )""",
        """            if near:
                course = near[0]
                # The wording says **where** the grade is missing.  "Your
                # record holds no result" reads as "you have no mark", and
                # a student whose teacher has sent them a marks sheet with
                # the mark in it is not to be told that they have none.
                lines.append(
                    f"Your SIMS transcript holds no grade for {course.code}."
                )
                if course.semester:
                    lines.append(
                        f"The register shows {course.code} for {course.semester}, "
                        f"and no grade has been entered for it in the transcript."
                    )""",
        "the transcript says where the grade is missing",
    )

    # -- answerer.py: the prepared answer knows the id --------------------
    splice(
        answerer,
        """    #: The register itself -- the courses **with their sections**.  The
    #: codes above are enough to name a course in a warning, but not
    #: enough to tell whose row it is: a row is the student's only when
    #: the course *and* the section match, which is the join that tells
    #: "my exam at 2:15 in room 513" from somebody else's.
    register: list[Any] = field(default_factory=list)""",
        """    #: The register itself -- the courses **with their sections**.  The
    #: codes above are enough to name a course in a warning, but not
    #: enough to tell whose row it is: a row is the student's only when
    #: the course *and* the section match, which is the join that tells
    #: "my exam at 2:15 in room 513" from somebody else's.
    register: list[Any] = field(default_factory=list)
    #: The student's own id, when the account's address carries it.  A
    #: marks sheet holds a row for every student of the class, and the
    #: register cannot say which of those rows is the student's -- the
    #: id can, because the sheet prints it beside every row.
    student_id: str = ""
    #: The course a question names by its number alone -- "my marks 403"
    #: is CSE403 -- and the code the search is widened with.
    named_course: str = \"\"
    #: The subjects the question was read for.  "results" is the one
    #: that says the question is about a mark, and a mark is the one
    #: question the student's own row in a sheet answers.
    topics: list[str] = field(default_factory=list)""",
        "the prepared answer knows the id",
    )

    # -- answerer.py: the search is widened with the code ----------------
    splice(
        answerer,
        """        kind = question_kind(question) or loose_kind(question)
        if not kind and history is not None and history.has_history:
            kind = _kind_from_history(history)
            if kind:
                search_query = f"{search_query} {KIND_WORDS.get(kind, '')}".strip()

        search = self.retriever.search(search_query, top_k=top_k, **search_kwargs)""",
        """        kind = question_kind(question) or loose_kind(question)
        if not kind and history is not None and history.has_history:
            kind = _kind_from_history(history)
            if kind:
                search_query = f"{search_query} {KIND_WORDS.get(kind, '')}".strip()

        # The register and the topics are read here, because a course
        # named by its number alone is searched for by its code.
        register = list(getattr(personal, "register", None) or [])
        topics = set(getattr(personal, "topics", None) or [])

        # A course named by its number alone is searched for by its code.
        #
        # "my marks 403" is "my CSE403 marks" with the letters left off,
        # and the teacher's sheet writes "CSE403-17 ..." on every row --
        # so a search for "403" on its own never reaches the student's
        # own row of it.  The code comes from the **register**: it is the
        # course of the running semester, which is what the question
        # means.
        #
        # The number is read only where the question is about a result.
        # "Room 403" is a room, and a room is not a course.
        named_course = ""
        if "results" in topics:
            from .. import personal as personal_layer

            named_course = personal_layer.the_course_of_a_bare_number(
                question,
                [
                    (
                        str(getattr(course, "code", "") or ""),
                        str(getattr(course, "semester", "") or ""),
                    )
                    for course in register
                ],
            )
        if named_course:
            search_query = f"{search_query} {named_course}".strip()
            # The gate judges the question with the number written as the
            # course: the student said "403" and the corpus writes
            # "CSE403", and judging the student on a word the corpus
            # never uses is how a question with the answer in it is
            # refused.
            gate_query = personal_layer.with_the_course_named(
                gate_query if gate_query is not None else question, named_course
            )

        search = self.retriever.search(search_query, top_k=top_k, **search_kwargs)""",
        "the search is widened with the code",
    )

    splice(
        answerer,
        """        register = list(getattr(personal, "register", None) or [])
        topics = set(getattr(personal, "topics", None) or [])
        cross_checked = \"\"""",
        """        cross_checked = \"\"""",
        "the register is read once",
    )

    splice(
        answerer,
        """            register_codes=register_codes(register),
            register=list(register),""",
        """            register_codes=register_codes(register),
            register=list(register),
            student_id=str(getattr(personal, "student_id", "") or ""),
            named_course=named_course,
            topics=sorted(topics),""",
        "the prepared answer is built",
    )

    # -- answerer.py: the student's own row ------------------------------
    splice(
        answerer,
        """            # A course in the question pins the row.  The student's own
            # row is the answer only when the question does not say
            # which course it is about: "when is my final exam" is
            # answered by their own row, and "when is my EEE308 lab
            # exam" is answered by EEE308's row, whether or not it is
            # theirs.
            if named:""",
        """            # The student's own row comes first, in a marks sheet as
            # much as in a schedule.  A sheet holds a row for every
            # student of the class, and the register cannot say which of
            # those rows is the student's -- but the student's id can,
            # because the sheet prints it beside every row.
            #
            # It is read only for a question about a mark: a question
            # about what the teacher said is answered by what the
            # teacher said.
            if "results" in (getattr(prepared, "topics", None) or []):
                own_row = self._the_student_s_own_row(
                    entries,
                    str(getattr(prepared, "student_id", "") or ""),
                    code=named[0] if named else "",
                )
                if own_row is not None:
                    position, hit, block = own_row
                    return hit, position, [block], True
            # A course in the question pins the row.  The student's own
            # row is the answer only when the question does not say
            # which course it is about: "when is my final exam" is
            # answered by their own row, and "when is my EEE308 lab
            # exam" is answered by EEE308's row, whether or not it is
            # theirs.
            if named:""",
        "the own row comes first",
    )

    splice(
        answerer,
        """    def _own_row(
        self,
        entries: list[tuple[int, SearchHit]],
        register: list[Any],
    ) -> tuple[int, SearchHit, str] | None:""",
        '''    def _the_student_s_own_row(
        self,
        entries: list[tuple[int, SearchHit]],
        student_id: str,
        *,
        code: str = "",
    ) -> tuple[int, SearchHit, str] | None:
        """The row in these documents that is the student's own.

        A marks sheet holds a row for every student of the class, and
        the row that is this student's is the one that carries their
        id.  The register cannot say which row it is -- a register
        holds courses, not students -- but the id can: the sheet prints
        the id of every student, and the account's address is that id.

        **Two copies of the same sheet are often in the phone.**  The
        teacher posts it, and posts it again after a mark is filled in;
        the first copy's row stops before the mark and the second
        copy's row carries it.  So a row that is the **beginning** of
        another row is that row before it was filled in, and it is left
        out: the fuller row is the answer, and quoting the shorter one
        beside it would read as a second mark.

        The course the question names has to be in the row, when the
        question names one: the row of another course is not the
        answer to a question about this one, even when it is the
        student's own row.
        """

        if not student_id:
            return None
        wanted = code.upper().strip()
        found: list[tuple[int, SearchHit, str]] = []
        for position, hit in entries:
            for block in (hit.chunk.text or "").split("\\n\\n"):
                key = block.strip()
                if not key:
                    continue
                if wanted and wanted not in key.upper():
                    continue
                if not _names_the_student(key, student_id):
                    continue
                found.append((position, hit, key))
        if not found:
            return None
        # The row that stops early is the same row before it was filled
        # in, so it is left out.
        kept = [
            row
            for row in found
            if not any(
                other[2] != row[2] and other[2].startswith(row[2]) for other in found
            )
        ]
        if not kept:
            kept = found
        # The fullest row first: it is the one that was filled in.
        kept.sort(key=lambda row: len(row[2]), reverse=True)
        return kept[0]

    def _own_row(
        self,
        entries: list[tuple[int, SearchHit]],
        register: list[Any],
    ) -> tuple[int, SearchHit, str] | None:''',
        "the own row is found",
    )

    # -- answerer.py: the helper that knows a row is the student's -------
    splice(
        answerer,
        '''def course_codes_in(text: str) -> list[str]:
    """The course codes a question names.

    A student who writes "when is my EEE308 lab exam" is asking about
    EEE308, and the answer has to be EEE308's row even when the
    document also holds a row of their own.
    """

    codes: list[str] = []
    for match in _COURSE_CODE.finditer(text or ""):
        code = match.group(1).upper() + match.group(2)
        if code not in codes:
            codes.append(code)
    return codes
''',
        '''def course_codes_in(text: str) -> list[str]:
    """The course codes a question names.

    A student who writes "when is my EEE308 lab exam" is asking about
    EEE308, and the answer has to be EEE308's row even when the
    document also holds a row of their own.
    """

    codes: list[str] = []
    for match in _COURSE_CODE.finditer(text or ""):
        code = match.group(1).upper() + match.group(2)
        if code not in codes:
            codes.append(code)
    return codes


#: The way a sheet prints a student's id beside their row: "Id:
#: 241337037", "Student ID: 241337037", "Roll: 241337037".  The label
#: is what tells the student's own row from a column of numbers in a
#: table that was read badly -- and a table read badly is a long block
#: of names and numbers, which is not a row at all.
_ID_FIELD = re.compile(
    r"\\b(?:student\\s*id|id|roll|reg(?:istration)?)\\s*[.:\\-]?\\s*(\\d{6,12})\\b",
    re.IGNORECASE,
)


def _names_the_student(text: str, student_id: str) -> bool:
    """Does this text name the student?

    The id is what a marks sheet prints beside every student's row, so
    the row that carries it is the student's own row.

    Two shapes are accepted, and the difference matters.  A row that
    **labels** the id -- "Id: 241337037" -- is a row, and it is the
    student's.  A block that merely carries the number is a table that
    was read badly: a long line of names and numbers, where the id is
    one of many, and it is not a row at all.
    """

    if not student_id:
        return False
    for match in _ID_FIELD.finditer(text or ""):
        if match.group(1) == student_id:
            return True
    # A short block that carries the number is a row of a table that was
    # read as columns: "| 9 | 241337037 | Md.Ragib Shriyer Soron | 25 |".
    if len(text or "") > 240:
        return False
    return bool(re.search(rf"\\b{re.escape(student_id)}\\b", text or ""))
''',
        "the helper that knows a row is the student's",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
