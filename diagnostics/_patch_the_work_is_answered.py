"""A question about the student's own work is answered as an answer.

Three faults, one question.  The student asked "What do I need to
include in the Assignment on Pathao's Web Technologies for 263
CSE403.17 Internet and Web Technologies?" and got a wall of quoted
passages: the SIMS courses, the timetable, the profile, the register
and the classroom -- and no answer.

* **The passages were off topic.**  The question is about the work in a
  course, and the course code in it made the assistant read the
  register as well -- so the courses, the timetable and the profile
  were handed to the model beside the classroom.  Six passages, and the
  model answered none of them.

* **The question was read as two questions.**  "Internet **and** Web
  Technologies" is a course title, and the "and" made the question two
  parts -- so when the model did not answer, every passage of the
  record was quoted one after another.

* **The model was told the record cannot answer it.**  The rule that
  tells the model when a source holds no answer of its own was read
  against the coursework: the assignment carries no description, so the
  model said it could not find it -- while the teacher's own post, in
  front of it, listed the very topics the assignment was about.  A
  prompt that names the coursework, and says what those sources are for,
  is answered with the Pathao topics; measured four times out of four,
  and only in the **system** prompt -- in the prompt beside the
  sources the same model declined.

The patch is bytes on purpose: each file keeps its own line endings.

    C:\\Python314\\python.exe diagnostics\\_patch_the_work_is_answered.py
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def splice(path: pathlib.Path, old: str, new: str, *, why: str) -> None:
    """Replace ``old`` with ``new``, in the file's own line endings."""

    data = path.read_bytes()
    text = data.decode("utf-8")
    eol = "\r\n" if "\r\n" in text else "\n"
    old_block = old.replace("\n", eol)
    new_block = new.replace("\n", eol)
    if old_block not in text:
        if new_block in text:
            print(f"  already done: {why}")
            return
        raise SystemExit(f"  NOT FOUND in {path.name}: {why}")
    if text.count(old_block) != 1:
        raise SystemExit(f"  ambiguous in {path.name}: {why}")
    path.write_bytes(text.replace(old_block, new_block).encode("utf-8"))
    print(f"  patched: {why}")


def main() -> int:
    prompts = ROOT / "campus_pu" / "llm" / "prompts.py"
    answerer = ROOT / "campus_pu" / "grounding" / "answerer.py"
    personal = ROOT / "campus_pu" / "personal.py"

    # -- 1. the prompt for a question answered from the coursework -------
    splice(
        prompts,
        '''SYSTEM_PROMPT_EXTERNAL = _SYSTEM_PROMPT_TEMPLATE.format(
    refusal="I could not find a reliable answer to that.",
    advice=" Say what you looked for and where. Do not guess. Do not estimate.",
    extra=(
        "9. Some of the sources are pages from the open web, and they are "
        "labelled E. They are somebody else's words, and they are a "
        "legitimate answer: when one of them answers the question, answer "
        "from it and say plainly that the answer comes from that page and "
        "give its URL. The university does not have to publish something for "
        "a question about the world to have an answer.\\n"
    ),
)
''',
        '''SYSTEM_PROMPT_EXTERNAL = _SYSTEM_PROMPT_TEMPLATE.format(
    refusal="I could not find a reliable answer to that.",
    advice=" Say what you looked for and where. Do not guess. Do not estimate.",
    extra=(
        "9. Some of the sources are pages from the open web, and they are "
        "labelled E. They are somebody else's words, and they are a "
        "legitimate answer: when one of them answers the question, answer "
        "from it and say plainly that the answer comes from that page and "
        "give its URL. The university does not have to publish something for "
        "a question about the world to have an answer.\\n"
    ),
)

#: The prompt for a question answered from the student's **coursework**.
#:
#: The record holds the student's facts: their CGPA, their dues, the
#: courses on their register.  The coursework holds something else: what
#: the teacher **wrote**, and what the work itself asks for.  A model
#: told to answer from the record read the coursework as more of the
#: same, and said so: "I could not find that in the Presidency
#: University documents I have" -- while the teacher's own post, in
#: front of it, listed the very topics the assignment was about.
#:
#: The assignment carries no description of its own, and that is the
#: honest half of the answer; the other half is what the teacher wrote.
#: A prompt that says so gets the whole answer.  It is measured in the
#: **system** prompt: the same sentence beside the sources, in the user
#: prompt, was ignored and the model declined as before.
SYSTEM_PROMPT_COURSEWORK = _SYSTEM_PROMPT_TEMPLATE.format(
    refusal="I could not find that in the Presidency University documents I have.",
    advice=" Then suggest which office the student should contact. Do not guess. Do not estimate.",
    extra=(
        "9. Some of the sources are the student's coursework: their "
        "assignments, their materials, and what their teachers posted in "
        "the course. A question about what an assignment asks for, or "
        "what to include in it, is answered from those. The teacher's "
        "posts often say what the work is about -- a post that lists the "
        "topics of a course's exam tells the student what the work on that "
        "topic is. If the work itself carries no description, say that in "
        "one line and then give what the teacher's post says about it; do "
        "not decline the whole question because that one line is "
        "missing.\\n"
    ),
)
''',
        why="the prompt for a question answered from the coursework",
    )

    # -- 2. the answerer asks for that prompt ----------------------------
    splice(
        answerer,
        """    SYSTEM_PROMPT,
    SYSTEM_PROMPT_EXTERNAL,
""",
        """    SYSTEM_PROMPT,
    SYSTEM_PROMPT_COURSEWORK,
    SYSTEM_PROMPT_EXTERNAL,
""",
        why="the import of the coursework prompt",
    )

    splice(
        answerer,
        '''        language = str(getattr(prepared, "language", "") or "")
        if prepared.web_sources:
            return system_prompt_in(language, SYSTEM_PROMPT_EXTERNAL)
        return system_prompt_in(language, SYSTEM_PROMPT)
''',
        '''        language = str(getattr(prepared, "language", "") or "")
        if prepared.web_sources:
            return system_prompt_in(language, SYSTEM_PROMPT_EXTERNAL)
        if _has_coursework(prepared):
            # The coursework is not the record.  The model was told, in
            # rule 9, what those sources are for -- otherwise it read
            # them as more of the student's facts and declined a question
            # they answered.
            return system_prompt_in(language, SYSTEM_PROMPT_COURSEWORK)
        return system_prompt_in(language, SYSTEM_PROMPT)
''',
        why="the coursework prompt is used when the coursework is a source",
    )

    # -- 3. the helper that knows the coursework is there ----------------
    splice(
        answerer,
        '''def _personal_source(
''',
        '''def _has_coursework(prepared: PreparedAnswer) -> bool:
    """Is the student's coursework among the sources?

    The classroom passage is added only for a question about the
    student's own work, so its being there is the answer.
    """

    for source in getattr(prepared, "personal_sources", None) or []:
        origin = str(getattr(source, "origin", "") or "").strip().lower()
        if origin == "google classroom":
            return True
    return False


def _personal_source(
''',
        why="the helper that sees the coursework among the sources",
    )

    # -- 4. a question about the work does not read the register --------
    splice(
        personal,
        '''    # A course code in the question is a question about the register.
    # "I dont have ENG 105" says nothing that is a topic word -- no
    # "course", no "register", no "taking" -- so it read no topic at
    # all, the register was never read, and the student was told their
    # record held nothing.  The code is the subject: the question is
    # about whether that course is on the register, and the register is
    # what answers it.
    if "courses" not in topics and _course_codes_in(question):
        topics.append("courses")
''',
        '''    # A course code in the question is a question about the register.
    # "I dont have ENG 105" says nothing that is a topic word -- no
    # "course", no "register", no "taking" -- so it read no topic at
    # all, the register was never read, and the student was told their
    # record held nothing.  The code is the subject: the question is
    # about whether that course is on the register, and the register is
    # what answers it.
    #
    # Unless the question is about the **work** in that course.  "What
    # do I need to include in the assignment for CSE403?" is not about
    # the register -- the classroom holds the answer -- and reading the
    # register, the timetable and the profile beside it is noise.  The
    # model was handed six passages for that question and answered none
    # of them; what the student read was the six passages quoted one
    # after another.
    if (
        "courses" not in topics
        and "coursework" not in topics
        and _course_codes_in(question)
    ):
        topics.append("courses")
''',
        why="a question about the work does not read the register",
    )

    # -- 5. the two halves have to be about different things -------------
    splice(
        personal,
        '''    lowered = (question or "").lower()
    if not any(word in lowered for word in _CONJUNCTIONS):
        return False
    # Two topics, and not one topic mentioned twice: "my grades and my
    # grade" is one question.
    return len(set(detect_topics(question))) >= 2
''',
        '''    lowered = (question or "").lower()
    for conjunction in _CONJUNCTIONS:
        if conjunction not in lowered:
            continue
        # **The two halves have to be about different things.**  The word
        # "and" is also part of a course title -- "263 CSE403.17 Internet
        # and Web Technologies" -- and a question read as two parts is
        # answered with every passage of the record quoted one after
        # another: the courses, the timetable, the profile, the register
        # and the classroom, for a question about one assignment.
        #
        # So the halves are read apart, and the question has parts only
        # when each half carries a subject the other half does not.  "my
        # grades and my grade" is one question: the same subject twice.
        left, _, right = lowered.partition(conjunction)
        left_topics = set(detect_topics(left))
        right_topics = set(detect_topics(right))
        if left_topics - right_topics and right_topics - left_topics:
            return True
    return False
''',
        why="the two halves of a question have to be about different things",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
