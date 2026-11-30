"""The README's web section, for the rule that has changed.

The section was headed "The open web answers the world".  The web is
for this university now: it fills a gap in what the university
published, and it is not a general search engine behind a university
corpus.
"""

from __future__ import annotations

import pathlib

README = pathlib.Path(__file__).resolve().parent.parent / "README.md"

OLD = """### The open web answers the world; the university answers the university

Most questions are the university's to answer, and for those the corpus
is the only source that is used. But some questions are about the world
outside it: what other universities charge, how a grading system works
elsewhere, what the weather is doing in Dhaka today.

For those, the assistant searches the open web \u2014 but the decision is
made **in code**, not by the model. A question about your own record is
never searched: no web page is the authority on you.
"""

NEW = """### The open web fills a gap; the university answers the university

Most questions are the university's to answer, and for those the corpus
is the only source that is used. The open web is asked about one thing
only: a question about **this** university that the university's own
documents did not answer. It fills the gap, and the answer says which
page it came from and gives its URL.

It is not a general search engine behind a university corpus. A question
about another university -- what they charge, how their grading works
-- is not searched and not answered: this assistant is for one
university, and it does not answer for anybody else. The weather in
your own city is the one thing outside it that is still answered,
because it is a lookup of where you are standing rather than a search.

The decision is made **in code**, not by the model. A question about
your own record is never searched: no web page is the authority on you.
"""


def main() -> int:
    raw = README.read_bytes().decode("utf-8")
    text = raw.replace("\r\n", "\n")
    if "The open web fills a gap" in text:
        print("already done")
        return 0
    if text.count(OLD) != 1:
        raise SystemExit("the section could not be found: the file has changed")
    text = text.replace(OLD, NEW, 1)
    README.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    print(f"{README}: 1 change")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
