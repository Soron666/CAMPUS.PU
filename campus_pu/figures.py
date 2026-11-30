"""Where the university's own pages give two different figures for one thing.

Why this exists
---------------
"What is the tuition fee for the BSc in CSE programme?" was answered with
**two totals**: 7,47,800/- and 7,29,800/-, and the student could not tell
which one the university charges.

Both figures are in the corpus, and both are the university's own words:

* the **Admissions** pages, the **academic calendar** and the **CSE
  department's own fee page** give the Day Batch total as 7,47,800/-;
* the CSE department's **"Programs Offering"** page gives 7,29,800/-.

That page is the odd one out: one page of many, and the one whose merit
scholarship scale differs from every other fee table on the site.  A
student asking what the programme costs needs the figure the university's
admissions pages publish, and a note that one page differs.

So the conflict is **curated**, not guessed.  The pages were read and
compared, and the outcome is written down here: which figure the
university publishes, which page carries the other one, and what to say
when both are in front of the model.  A curator can be wrong; a heuristic
that picks the largest number cannot be argued with.

The note goes **into the passage** that carries the odd figure.  A note
outside the passages is a note the model does not read -- the same
reason the missing attendance page is written into the passage rather
than left in a list of remarks.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class FigureConflict:
    """One figure the university publishes, and one page that differs."""

    #: What the figure is about, in the words a student would use.
    what: str
    #: The figure the university publishes.
    published: str
    #: The figure the one odd page gives instead.
    other: str
    #: Which of the university's pages publish the figure.
    published_by: str
    #: Which page gives the other figure.
    differs_on: str


#: The conflicts that have been checked by hand.  One entry per figure
#: the university publishes in two versions.
CONFLICTS: tuple[FigureConflict, ...] = (
    FigureConflict(
        what="the BSc in CSE Day Batch total tuition fee",
        published="7,47,800",
        other="7,29,800",
        published_by=(
            "the university's admissions tuition-fee page, its academic "
            "calendar and the CSE department's own fee page"
        ),
        differs_on="the CSE department's 'Programs Offering' page",
    ),
)


def _digits(value: str) -> str:
    """The digits of a figure, with every separator taken out.

    The same figure is written two ways in the corpus -- "7,47,800/-" by
    the department's page and "747,800/-" by the admissions pages -- so
    the figures are compared by their digits alone.
    """

    return re.sub(r"[^0-9]", "", value or "")


def carries(text: str, figure: str) -> bool:
    """Does this passage carry this figure?"""

    wanted = _digits(figure)
    if not wanted:
        return False
    return wanted in _digits(text)


def notes_for(bodies: list[str]) -> dict[int, str]:
    """The note to add to each passage, by its position in the list.

    A note is only written when the conflict is **actually in front of
    the model**: the passage with the odd figure and a passage with the
    published figure.  One figure alone is not a conflict, and a passage
    that carries neither is left alone.
    """

    notes: dict[int, str] = {}
    for conflict in CONFLICTS:
        odd = [
            position
            for position, body in enumerate(bodies)
            if carries(body, conflict.other)
        ]
        published = [
            position
            for position, body in enumerate(bodies)
            if carries(body, conflict.published)
        ]
        if not odd or not published:
            continue
        note = (
            f"Note on this figure: this page gives {conflict.other} for "
            f"{conflict.what}, while {conflict.published_by} give "
            f"{conflict.published} for the same row. Where the sources "
            f"disagree on this figure, give the figure the university's "
            f"admissions pages publish ({conflict.published}), and say that "
            f"this one page ({conflict.differs_on}) differs."
        )
        for position in odd:
            notes[position] = note
    return notes
