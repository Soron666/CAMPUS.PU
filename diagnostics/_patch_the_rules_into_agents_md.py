"""The rules this round learned, written into AGENTS.md.

The file is CRLF and must stay CRLF, so the bytes are read, the text
is normalised, the change is made, and the file is written back in the
endings it already had.
"""

from __future__ import annotations

import pathlib

AGENTS = pathlib.Path(
    r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu\AGENTS.md"
)

NEW_RULES = """126. **The model does the matching, and word-overlap is only the
    fallback.** The model is asked which passage answers the question
    -- "Which passage above answers the question? Answer with that
    passage's label and nothing else" -- and its answer is the one
    that is used. Counting words was never enough: "what" and "my"
    are the shape of a question, not its subject, and a gap note that
    shares "exam" with the question won.
127. **A note about what the record does not hold is not the answer.**
    "What is my exam syllabus" came back as "the exam page of your
    SIMS could not be read" while the classroom passage beside it held
    the teacher's own post about that very syllabus. So the rescue
    fires for the student's own record too (not only when the corpus
    opened the gate), and the note that goes with it names the
    gap-note passages **by their labels**: "one of these is a note"
    leaves the model to work out which one, and "P4 is a note" does
    not.
128. **A passage is cut around the words of the question, and it is cut
    in three.** The classroom holds every course, every assignment and
    every post, and the teacher's post sits in the middle of it; the
    passage that answers "when is my next exam" is 5,400 characters of
    "these courses are NOT on the student's register", and the
    student's own rows are at the **end** of it. So the head, the
    window around the question's words and the tail are shown together,
    and the model is shown the same three, so the model sees what the
    student will be shown.
129. **A Bangla question is matched by the English words it stands
    for.** The passages are in English and the question is not, so the
    glossary's words are asked for as well: without them every
    comparison came out at zero and the passage that held the answer
    looked like a passage that held nothing.
130. **"Give reply in English" is the last answer in the other
    language.** It is recognised only when it says nothing else, so
    "what does the syllabus say in English?" is still a question. The
    previous question is asked again, rule 6 of the system prompt is
    **replaced** rather than obeyed, and the thread is not shown to
    the model: the model copies the answer it can see, and the thread
    holds the answer the student is asking to leave.
131. **A lecture is not an assignment.** Google says what kind a piece
    of coursework is, and the command and the classroom passage both
    read it now. Telling a student they have work to do that they do
    not have is telling them something false.
132. **A correction is the last question asked again.** "These are
    lectures not assignments" names a word of the last answer and
    denies it. It is narrow on purpose -- "I do not have assignment 1"
    denies "have", which the last answer did not say, and that is a
    new question -- and when the last answer was a command's, the
    command is done again.
133. **The account lives in one place on the machine.** The accounts,
    the connections, the conversations, the records and the key they
    are encrypted with live in `%LOCALAPPDATA%\\CAMPUS.PU`, shared by
    every copy of CAMPUS.PU, so a connection the student made once is
    a connection they keep. The accounts of an older copy are brought
    there when it starts -- the newest of each service wins -- and the
    old file is never taken away. A copy that is told where it lives
    (`--root`) keeps everything of its own and is a separate
    installation.
"""

OLD_COUNT = "python run_tests.py            # 1067 tests"
NEW_COUNT = "python run_tests.py            # 1288 tests"


def main() -> int:
    raw = AGENTS.read_bytes()
    crlf = raw.count(b"\r\n") > raw.count(b"\n") / 2
    text = raw.decode("utf-8").replace("\r\n", "\n")
    if "126. **The model does the matching" in text:
        print("AGENTS.md: already patched")
        return 0
    anchor = "\n\n## Things that are known to be awkward\n"
    if anchor not in text:
        print("AGENTS.md: the anchor was not found")
        return 1
    text = text.replace(anchor, "\n" + NEW_RULES + anchor, 1)
    if OLD_COUNT in text:
        text = text.replace(OLD_COUNT, NEW_COUNT, 1)
    out = text.replace("\n", "\r\n") if crlf else text
    AGENTS.write_bytes(out.encode("utf-8"))
    print("AGENTS.md: patched")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
