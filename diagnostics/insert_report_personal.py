"""Add the personal-assistant sections to the build report.

The report is CRLF, and every edit to it goes through a script like this
one, because a text editor that quietly writes LF into a CRLF file makes
the whole document show up as changed in the diff.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPORT = Path(__file__).resolve().parents[1] / "docs" / "BUILD_REPORT.md"

NEW_SECTIONS = """\
## 5.37 An account is what makes "my" mean something

The system answered questions about the university. It could not answer
a question about the student, and the reason was not a missing
connector -- it was that "my" had no referent. There was one user and
it was everyone.

So the personal layer was built in three pieces, and they are worth
naming separately because they fail differently.

**The account.** `campus_pu/accounts.py` keeps the students in one
SQLite file with their own password -- PBKDF2-HMAC-SHA256, 240,000
rounds, a per-user salt -- and their sessions in another table. The
session token in the cookie is opaque and is stored as a hash, so a
copy of the database is not a copy of anybody's sessions. `accounts.py`
never stores a password in the clear and never returns one.

**The connector.** `campus_pu/integrations/sims.py` signs in to SIMS with
the student's own username and password, keeps the cookie jar in
memory, and reads the pages it knows about. It is a Croogo application
on CakePHP 2, and the login is `POST /users/login` with
`data[User][username]` and `data[User][password]`. The connector
treats each page as optional and records an error against the ones it
could not reach, rather than failing the whole read.

**The resolver.** `campus_pu/personal.py` decides whether a question is
about the student, collects the evidence that answers it, and hands it
over as citable passages labelled `P1`, `P2`.

The three are separate because the middle one is the one that touches a
secret, and because the outer two are the ones that can be tested
without anybody's real password.

## 5.38 The password was in the database in the clear

The first version of the connector store kept the SIMS password as
text. It was not exposed by anything -- there was no endpoint that
returned it, and no log line that printed it -- but "no endpoint
returns it" is a property of the code around it, not of the data, and
the data is what a copy of the file gives away.

`campus_pu/secrets.py` now encrypts every credential at rest: HMAC-
SHA256 in counter mode, encrypt-then-MAC, with the master key in a
file beside the database that is created on first use with restrictive
permissions. `tests/test_personal.py` reads the raw column and asserts
the plaintext is not in it.

The interface shows a *hint*, and for a password the hint is not
derived from the password at all. The first version of the API showed
the last four characters -- "four characters of somebody's SIMS
password is four characters of their password" -- and that was changed
before it shipped. The panel now says "password saved" and stops
there.

## 5.39 The topic word was not the question

"Attendance" is in the trigger list, so "How much have I missed?"
found the attendance topic and went to SIMS for the answer. Then
"What is the attendance policy?" found the same topic and went to SIMS
as well -- and the answer it got back was the student's own attendance
count, attached to a question about the university's rules.

The rule that came out of it is about the *words*, not the topics:
"what is the ..." is the university's, "what is **my** ..." is yours,
and a question that names a rule, a policy or a regulation is the
university's whatever else it mentions. A bare topic -- "attendance?"
on its own -- is the student's.

The first cut of that rule got the common cases right and the awkward
ones wrong: "How is the CGPA calculated?" is a question about the
formula, and it has no first-person word in it, so it fell through to
the topic fallback and would have read the student's account. Framing
("how is the", "what does the") had to be checked before the topic,
not after.

## 5.40 The trigger words still had their punctuation on

This one is worth recording because it is the kind of bug that looks
like a model problem.

`detect_topics` matched trigger words with `word in words`, where
`words` came from `question.lower().split()`. Splitting does not
remove punctuation, so "attendance?" was never equal to "attendance"
and "What is my attendance?" -- the most obvious personal question
there is -- detected **no topics at all**. The resolver found no topic,
collected nothing, and the student was told their own attendance was
not available while the corpus was asked about a subject the corpus had
never heard of.

The fix was one line: strip the punctuation off each word before
comparing it. The test that would have caught it is
`test_topic_detection`, and it is in the suite now.

## 5.41 A personal source has to be a source, or the citation lies

The student's attendance is evidence, so it is a source: it is
labelled, it is citable, and it is verified like any other passage.
Getting that wrong in either direction is bad.

If a personal source is *not* treated as a source, the extractive
fallback parses the prompt's source blocks and silently drops anything
it does not recognise -- so the personal record was thrown away and the
answer came from the corpus alone, with no error anywhere. The parse
now accepts `[P1]` as well as `[S1]`.

If a personal source is treated as a source but the verifier does not
know the label, then a correct answer citing `[P1]` is reported to the
student as citing a passage that does not exist -- the system tells a
student their own attendance record was made up. `citations.CITATION_RE`
now knows both.

The prompt says what the personal sources are, and says it **only when
there are any**. With no personal evidence the prompt is byte-for-byte
what it always was, so the measured behaviour of the corpus-only
assistant does not move by a character.

## 5.42 The refusal gate had to learn about a second kind of evidence

The gate answers one question: is there enough evidence to answer? It
was written for one kind of evidence -- the corpus -- and the corpus
cannot contain one student's attendance. So "how much have I missed?"
was refused, correctly by the gate's own logic and wrongly in fact.

The gate now has a second door: the student's own record is enough to
answer, even when the corpus had nothing about the question. The
corpus passages are only offered to the model when the corpus passed
its own gate, because passages the gate rejected are not about the
question and putting them in front of the model only invites it to
quote them.

The confidence reported for a personal answer is 1.0, and that is
deliberate. The corpus confidence is a *retrieval score* -- how well
the passages matched -- and it has no meaning for a fact read out of
the student's own account. Borrowing a number from the wrong scale
would be worse than saying that the record is the record.

## 5.43 The conversation had to belong to somebody

Two students on one machine, one browser, two threads. The
conversation was keyed by a session id the browser sent, which meant
that the second student could see the first student's questions and
answers -- and, worse, could continue them.

The key is now the account, not the browser:

```python
if user is not None:
    return f"user-{user.id}"
return session_id or "default"
```

The browser's session id still works for a signed-out visitor, so the
corpus-only assistant behaves exactly as it did before.

## 5.44 The university's own website disagrees with itself

While checking the fee answer in the browser, the assistant gave
7,29,800/- for the BSc in CSE day-batch total fee. The passage it had
been given said 7,47,800/-. Both numbers are in the corpus, both come
from `presidency.edu.bd`, and both pages were fetched by the crawler
on different days.

`diagnostics/audit_conflicts.py` now looks for this across the whole
index: a labelled value, the same programme, the same label, two
different numbers, two different documents. It finds eight such pairs,
and the CSE day-batch total is one of them. The per-credit figure --
4,700/- -- is the same on every page.

Nothing in the assistant is broken here, and the fix is not in the
assistant: the university changed one of its pages after the crawler
had already saved the other one. But a student comparing a fee with the
admission office's figure deserves to know that the *website* is the
thing that disagrees with itself, and the citation is where that
becomes visible. It is recorded in the README's limitations, and it is
the reason the browser check asserts the per-credit figure rather than
the total.

The browser check is also honest about the model now. A 1B model on a
CPU copies a seven-digit figure correctly perhaps half the time, and
when it does not, it mangles the digits. The check asks up to three
times and prints how many attempts it took, rather than hiding the
variance behind a single sample or quietly dropping the assertion.
The deterministic half -- that the *passage* carries the labels -- is
checked separately and does not depend on the model at all.
"""


def main() -> int:
    text = REPORT.read_text(encoding="utf-8", newline="")
    if "\r\n" not in text:
        print("the report is not CRLF; refusing to touch it")
        return 1
    if "5.37 An account is what makes" in text:
        print("the sections are already there")
        return 0

    marker = "## 6. Reproducing this"
    if marker not in text:
        print("marker not found")
        return 1

    # The new sections are written with LF and then converted, so the
    # file keeps one line-ending style from end to end.
    body = NEW_SECTIONS.replace("\n", "\r\n")
    text = text.replace(marker, body + "\r\n" + marker, 1)

    # -- section 1: the table of what exists --
    old_http = (
        "| HTTP service | FastAPI, `/` `/chat` `/chat/history` `/ask` `/search` "
        "`/health` `/corpus` `/knowledge` `POST /knowledge` `/corrections` `/api` |"
    )
    new_http = (
        "| HTTP service | FastAPI, `/` `/chat` `/chat/history` `/ask` `/search` "
        "`/health` `/corpus` `/knowledge` `POST /knowledge` `/corrections` `/api` |"
        "\r\n| Accounts | student accounts, PBKDF2 passwords, opaque session cookies; "
        "the account, not the browser, owns the conversation |"
        "\r\n| Personal evidence | the signed-in student's own SIMS record, Classroom "
        "coursework, calendar and meetings, cited as `P1`, `P2` |"
        "\r\n| Connectors | SIMS, Google Classroom/Calendar/Meet, Zoom, WhatsApp -- "
        "each one the student's own credentials, each one honestly \"not connected\" "
        "until it is |"
    )
    if old_http not in text:
        print("the HTTP row was not found")
        return 1
    text = text.replace(old_http, new_http, 1)

    text = text.replace(
        "| Tests | 231 tests, no network, no model, no GPU |",
        "| Tests | 267 tests, no network, no model, no GPU |",
        1,
    )

    REPORT.write_text(text, encoding="utf-8", newline="")
    print("the build report now has sections 5.37 to 5.44")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
