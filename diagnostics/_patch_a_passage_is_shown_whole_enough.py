"""A passage is shown whole enough to answer from.

Two things were wrong with the window a passage was cut down to.

**The window could cut off the answer.**  The passage that answers
"when is my next exam" is the register checked against the schedules,
and it is 5,400 characters of "these courses are NOT on the student's
register" -- the student's own rows are at the **end** of it.  The
window was cut around the question's words, and the words "exam"
appear mostly in the noise ("LAB Exam routine"), so the window held
the noise and not the answer.  So the passage is shown as three
parts: the head, the window around the question's words, and the tail.
The answer is in one of the three.

**And when the model chose nothing, the answer was a refusal.**  The
student was told "I could not find that in your own record" while the
passage that holds the answer was in front of the model.  Now the
passage that holds the most of the question's subject words is quoted
instead -- and a question the record holds nothing about shares no
words with any passage, so the refusal still stands for it.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")
ANSWERER = ROOT / "campus_pu" / "grounding" / "answerer.py"

EDITS: list[tuple[str, str]] = [
    # The window, and the head and the tail of the passage around it.
    (
        '''        step = max(200, limit // 4)
        last = max(0, len(text) - limit)
        # The last window matters as much as the first: the teacher's
        # post is often at the end of the classroom listing, and a
        # window that never reached the end would never find it.
        starts = list(range(0, last + 1, step))
        if last not in starts:
            starts.append(last)
        best_start = 0
        best_score = -1
        for start in starts:
            window = text[start:start + limit].lower()
            score = sum(window.count(word) for word in words)
            if score > best_score:
                best_score = score
                best_start = start
        if best_score <= 0:
            # Nothing in the passage speaks to the question, so the head
            # of it is what there is.
            return text[:limit]
        # The window is moved so that the words the question uses sit
        # near the front of it: the answer is in the middle of a
        # passage, and the student is shown the answer, not the list
        # that comes before it.
        window = text[best_start:best_start + limit].lower()
        anchor = min(
            (window.find(word) for word in words if window.find(word) >= 0),
            default=0,
        )
        start = best_start + max(0, anchor - limit // 4)
        # The window starts on a line, so a passage is not cut through
        # the middle of one.
        head = text.rfind("\\n", 0, start)
        if head != -1:
            start = head + 1
        return text[start:start + limit]
''',
        '''        step = max(200, limit // 4)
        last = max(0, len(text) - limit)
        # The last window matters as much as the first: the teacher's
        # post is often at the end of the classroom listing, and a
        # window that never reached the end would never find it.
        starts = list(range(0, last + 1, step))
        if last not in starts:
            starts.append(last)
        best_start = 0
        best_score = -1
        for start in starts:
            window = text[start:start + limit].lower()
            score = sum(window.count(word) for word in words)
            if score > best_score:
                best_score = score
                best_start = start
        if best_score <= 0:
            # Nothing in the passage speaks to the question, so the head
            # of it is what there is.
            return text[:limit]
        # The window is moved so that the words the question uses sit
        # near the front of it: the answer is in the middle of a
        # passage, and the student is shown the answer, not the list
        # that comes before it.
        window = text[best_start:best_start + limit].lower()
        anchor = min(
            (window.find(word) for word in words if window.find(word) >= 0),
            default=0,
        )
        start = best_start + max(0, anchor - limit // 4)
        # The window starts on a line, so a passage is not cut through
        # the middle of one.
        head = text.rfind("\\n", 0, start)
        if head != -1:
            start = head + 1

        # The window alone is not the passage: the answer is often at
        # the **end** of it.  The passage that answers "when is my next
        # exam" is 5,400 characters of "these courses are NOT on the
        # student's register", and the student's own rows are at the
        # end of it -- while the question's own words ("exam") are in
        # the noise at the top.  So the head and the tail are shown
        # with it, and the answer is in one of the three.
        parts: list[str] = []
        if start > 0:
            beginning = text[:400].rstrip()
            if beginning:
                parts.append(beginning)
        parts.append(text[start:start + limit].rstrip())
        if start + limit < len(text):
            end = text[-700:].lstrip()
            if end:
                parts.append(end)
        return "\\n...\\n".join(parts)
''',
    ),
    # When the model chose nothing and no passage is a gap note, the
    # passage that holds the question's words is quoted instead of a
    # refusal.
    (
        '''        for source in gaps:
            return self._quoted_passage(
                prepared,
                source,
''',
        '''        if content:
            # The model chose nothing and no passage is a gap note, and
            # the student was told "I could not find that in your own
            # record" while the passage that holds the answer was in
            # front of the model.  So the passage that holds the most
            # of the question's subject words is quoted instead.
            #
            # A question the record holds nothing about shares no
            # words with any passage, so the refusal still stands for
            # it.
            asked = self._asked_words(
                getattr(prepared, "question", "") or "",
                getattr(prepared, "groups", None),
            )
            holding = self._closest_source(prepared, content)
            if holding is not None and self._shared_words(holding, asked) > 0:
                return self._quoted_passage(
                    prepared,
                    holding,
                    "The model did not answer, so the passage that holds the "
                    "answer is quoted instead.",
                )

        for source in gaps:
            return self._quoted_passage(
                prepared,
                source,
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
        return True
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
    return 0 if patch(ANSWERER, EDITS, "The answer is in one of the three") else 1


if __name__ == "__main__":
    raise SystemExit(main())
