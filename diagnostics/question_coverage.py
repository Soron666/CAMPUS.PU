"""What the assistant can actually answer.

The catalogue (``benchmark/student_questions.json``) is the inventory of
the question space: every kind of question a student can ask, written the
way students write them.  This script runs that inventory against the
running assistant and says, for each question, whether it was answered,
refused, or answered from the wrong place.

**Why it is a script and not a claim.** "It can answer all of them" is not
something a document can say about itself.  It is a number, and the number
has to be measured against the running system -- the same way the retrieval
measurement is -- because the difference between "the corpus holds the
answer" and "the assistant gives the answer" is exactly where the real
failures live.

**What it reports, per question.**

* ``answered``  -- an answer was given and it does not refuse.
* ``refused``   -- the assistant declined.  For a question whose answer is
  not there, that is **correct**: an honest refusal is a pass.
* ``wrong``    -- an answer was given but the answer is not the one the
  question was about: it names a row of somebody else's, or it comes from
  the corpus when the question was about the student's own record.
* ``failed``   -- the model could not be reached at all.

And per category, so that a gap shows up as a number rather than as an
anecdote.

The run needs a signed-in account: a third of the catalogue is about the
student's own record, and an unsigned-in assistant answers none of it.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DEFAULT_CATALOGUE = ROOT / "benchmark" / "student_questions.json"
REPORT_PATH = HERE / "coverage-report.json"

#: The kinds of source the answer may come from.  A question about the
#: student's own record answered out of the public corpus is a wrong
#: answer, not a rough one.
RECORD = "record"
DOCUMENT = "document"
CORPUS = "corpus"
CALCULATION = "calculation"
WEB = "web"
NONE = "none"


def ensure_ascii_stream() -> None:
    """Keep the Bangla in the report readable on a Windows console.

    The report holds Bangla questions, and the default console encoding
    on this machine cannot print it -- which turns a line of output into
    an error and stops the run at the first Bangla question, hiding the
    very questions the report is about.
    """

    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001 - a console is not worth failing over
            pass


def load_catalogue(path: Path) -> list[dict[str, Any]]:
    """The questions, from the catalogue file."""

    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        return list(data.get("questions") or [])
    return list(data or [])


def session_cookie(raw: str) -> str:
    """The session token, whatever shape the caller passed it in.

    The cookie can be handed over three ways -- the token on its own, the
    whole ``campus_pu_session=...`` pair, or a whole cookie header with
    other cookies in it -- and the harness used to build the header from
    whatever it was given.  Given the whole pair it built
    ``campus_pu_session=campus_pu_session=...``, the service saw a token
    that matched no session, and every personal question came back
    "sign in and ask again".  A run in which the student is mysteriously
    signed out is a broken run, and it looks exactly like a broken
    assistant.
    """

    text = (raw or "").strip()
    if not text:
        return ""
    # A whole header: take the session cookie out of it.
    for piece in text.split(";"):
        name, _, value = piece.strip().partition("=")
        if name == "campus_pu_session" and value:
            return value
    # A whole pair, or the token alone.
    name, _, value = text.partition("=")
    if name.strip() == "campus_pu_session":
        return value.strip()
    return text


def who_is_signed_in(base: str, cookie: str) -> str | bool | None:
    """Who the service thinks is asking.

    ``True`` and the name when somebody is signed in, ``False`` when the
    service does not accept the cookie, and ``None`` when the service
    could not be asked at all.  The difference between "not signed in" and
    "not reachable" matters: one is a broken cookie, the other is a
    broken run.
    """

    request = urllib.request.Request(
        base + "/me",
        headers={"Cookie": f"campus_pu_session={session_cookie(cookie)}"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except Exception:  # noqa: BLE001 - the service may simply not be up
        return None
    if not payload.get("signed_in"):
        return False
    user = payload.get("user") or {}
    return str(user.get("name") or user.get("email") or "someone")


def ask(base: str, cookie: str, question: str, timeout: int = 300) -> dict[str, Any]:
    """One question, asked over the same door the browser uses.

    The timeout is generous because a question answered from the open
    web is the slowest question there is: the search, a few pages behind
    the results and the model call add up to about three minutes, and a
    harness that gives up before the answer arrives calls a slow answer
    a failure.
    """

    payload = json.dumps({"question": question}).encode("utf-8")
    request = urllib.request.Request(
        base + "/ask",
        data=payload,
        method="POST",
        headers={
            "Cookie": f"campus_pu_session={session_cookie(cookie)}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def sources_of(answer: dict[str, Any]) -> list[str]:
    """Where the answer came from, as a list of words.

    The **authority** on the source says what the source *is*, and it is
    the only reliable way to tell the three apart.

    Guessing from the document's title was wrong in a way that cost real
    accuracy: a student's own upload is titled "LAB Exam routine cse",
    not "your document", so every answer read out of an uploaded file was
    counted as a corpus answer and then marked *wrong*.  Four of the
    seven "wrong" verdicts in the first run were that mistake and not a
    fault in the assistant.  The authority is set where the source is
    built -- "personal" for the student's own record, "supplied" for a
    file they uploaded, "official" for the university's own documents --
    and it cannot be confused by a title.
    """

    words: list[str] = []
    for source in answer.get("sources") or []:
        authority = str(source.get("authority") or "").strip().lower()
        if authority == "personal" or str(source.get("label", "")).startswith("P"):
            words.append(RECORD)
        elif authority in ("supplied", "student correction"):
            words.append(DOCUMENT)
        elif authority in ("external", "web"):
            words.append(WEB)
        else:
            words.append(CORPUS)
    return words


def cited_labels(text: str) -> set[str]:
    """The labels the answer **cites** in its own text.

    The sources *offered* to the model are not the sources the answer
    *came from*.  The record passages are offered for every question
    about the student, and the university's documents are offered for
    every question at all, so a list of the offered sources says only
    what was on the table.

    What says where the answer came from is the citation in the answer's
    own text: "[P1]" is the student's record, "[S3]" is the university's
    documents, "[E1]" is the open web.  "Who is the invigilator for my
    exam?" was answered with a teacher out of the faculty list, citing
    [S3] -- and the harness scored it "answered", because the record
    had been offered alongside.
    """

    return set(re.findall(r"\[([SPE]\d+)\]", text or ""))


def authority_of(answer: dict[str, Any]) -> dict[str, str]:
    """The label of every source offered, and what that source *is*.

    The authority is set where the source is built -- "personal" for the
    student's own record, "supplied" for a file they uploaded,
    "official" for the university's own documents -- and it cannot be
    confused by a title.  A student's upload is titled "LAB Exam routine
    cse", not "your document".
    """

    authorities: dict[str, str] = {}
    for source in answer.get("sources") or []:
        label = str(source.get("label") or "")
        if label:
            authorities[label] = str(source.get("authority") or "").strip().lower()
    return authorities


def _is_personal(authority: str) -> bool:
    return authority == "personal"


def _is_supplied(authority: str) -> bool:
    return authority in ("supplied", "student correction")


def _is_external(authority: str) -> bool:
    return authority in ("external", "web")


def _cites_something(text: str) -> bool:
    """Does the answer point at a source?

    A citation is what separates an answer from a refusal that says
    "I could not find that" and then says nothing.
    """

    return bool(re.search(r"\[(?:S|P|E)\d+\]", text or ""))


def judge(entry: dict[str, Any], answer: dict[str, Any]) -> str:
    """What happened with this question.

    **A question about the student has to be answered from the student's
    own side.**  That is the record or a file they uploaded -- both are
    theirs.  An answer read out of the university's public documents is
    marked *wrong*, because a public document cannot answer a question
    about one person: it either holds somebody else's row or it holds a
    rule and the question was about a number.
    """

    if answer.get("failed") or answer.get("error"):
        return "failed"
    text = str(answer.get("answer") or "")
    if answer.get("refused") or not text.strip():
        return "refused"
    # The phrase is looked for in the text with its whitespace put right:
    # the model wraps its lines, and "I could\nnot find that ..." is the
    # same refusal as "I could not find that ...".
    flat = re.sub(r"\s+", " ", text).lower()
    if "could not find" in flat and not _cites_something(text):
        # A refusal phrase on its own is a refusal.
        #
        # But an answer that **cites** something and carries a refusal
        # phrase beside it is a partial answer: "What is my CGPA and my
        # attendance?" is answered with the CGPA and a line saying the
        # attendance is not in the record.  The harness used to score
        # that as a refusal, and a question with two answers was scored
        # on the one that was missing.
        return "refused"

    source = str(entry.get("source") or CORPUS)
    if source == NONE:
        return "answered"

    words = sources_of(answer)
    # And the citations in the answer's own text: what it says it used,
    # and what each of those labels is.
    cited = cited_labels(text)
    authorities = authority_of(answer)
    kinds = {authorities.get(label, "") for label in cited}

    if source == RECORD and not any(
        _is_personal(kind) or _is_supplied(kind) for kind in kinds
    ):
        # The answer came from somewhere else.  For a question about the
        # student's own record that is a wrong answer: it is a fact about
        # somebody else, or about the university, presented as the
        # student's own.
        #
        # A file the student uploaded counts: it is theirs too.  The
        # record passages are offered for every question about the
        # student, so the offered sources cannot tell this apart -- only
        # the citation can.
        return "wrong"
    if source == DOCUMENT and not any(_is_supplied(kind) for kind in kinds):
        return "wrong"
    if source == WEB and not any(_is_external(kind) for kind in kinds):
        # The answer did not come from outside the university, so it is
        # either a stale copy of the corpus or a guess.
        return "wrong"
    if source == CORPUS and kinds and all(_is_personal(kind) for kind in kinds):
        # A public question answered out of the student's own record.
        return "wrong"
    return "answered"


def _ascii_digits(text: str) -> str:
    """The Bangla digits as the digits everybody writes.

    A student who asks in Bangla gets the answer in Bangla, and the
    number in it is written in Bangla digits: ০১৯৫৮-৬৫৮২৪৯.  The
    catalogue's expected keyword is the same number written the ASCII
    way, so the two have to be brought to the same alphabet before they
    are compared -- otherwise a correct answer is scored as a miss.
    """

    return text.translate(str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789"))


def keywords_present(answer: dict[str, Any], entry: dict[str, Any]) -> bool:
    """Are the expected words in the answer?"""

    wanted = [str(k).lower() for k in (entry.get("expected_keywords") or [])]
    if not wanted:
        return True
    text = _ascii_digits(str(answer.get("answer") or "").lower())
    return all(_ascii_digits(word) in text for word in wanted)


def rejudge(report_path: Path) -> int:
    """Judge a saved report again, without asking the model anything.

    A run is a set of answers and the judging is a reading of them, so
    the reading can be redone when the rule of judgement changes -- and
    it must be, because a rule that counts an answer read out of the
    student's own upload as an answer from the wrong side is measuring
    the harness, not the assistant.

    The report has to carry the sources with their authorities for this
    to be possible; a report without them cannot be re-judged, and says
    so.
    """

    data = json.loads(report_path.read_text(encoding="utf-8"))
    results = data.get("results") or []
    if not results:
        print("the report holds no results")
        return 1
    if "sources" not in results[0]:
        print("this report was written before the sources were recorded, and")
        print("cannot be judged again -- the answers are there, but not what")
        print("each citation points at.  Run the catalogue again.")
        return 1

    for item in results:
        answer = {
            "answer": item.get("answer") or "",
            "refused": bool(item.get("refused")),
            "failed": bool(item.get("failed")),
            "sources": item.get("sources") or [],
        }
        entry = {
            "source": item.get("source") or CORPUS,
            "expected_keywords": item.get("expected_keywords") or [],
        }
        item["verdict"] = judge(entry, answer)
        if item.get("expected_keywords"):
            item["missing_keywords"] = (
                []
                if keywords_present(answer, entry)
                else list(item["expected_keywords"])
            )

    data["results"] = results
    report_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print_summary(results, report_path)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:8077")
    parser.add_argument("--catalogue", default=str(DEFAULT_CATALOGUE))
    parser.add_argument("--only", default="", help="run one category only")
    parser.add_argument("--limit", type=int, default=0, help="stop after N")
    parser.add_argument("--cookie", default="", help="the session cookie")
    parser.add_argument(
        "--rejudge",
        default="",
        help="judge a saved report again, without asking the model anything",
    )
    parser.add_argument(
        "--merge",
        action="store_true",
        help="merge the questions of this run into the report of the last "
        "one, instead of replacing it",
    )
    parser.add_argument(
        "--attempts",
        type=int,
        default=3,
        help="how many times to ask a question that failed to run.  A "
        "timeout is the run failing, not the assistant refusing, and it "
        "must not be scored as a refusal.",
    )
    args = parser.parse_args()

    ensure_ascii_stream()

    if args.rejudge:
        return rejudge(Path(args.rejudge))

    questions = load_catalogue(Path(args.catalogue))
    if args.only:
        questions = [q for q in questions if q.get("category", "").startswith(args.only)]
    if args.limit:
        questions = questions[: args.limit]

    cookie = args.cookie
    if not cookie:
        print("no session cookie given; the personal questions will be refused.")
        print("sign in and pass the cookie of the session.")
    else:
        signed_in = who_is_signed_in(args.base, cookie)
        if signed_in is False:
            print("")
            print("!! the service does not accept this session cookie.")
            print("!! every personal question would come back 'sign in and ask")
            print("!! again', and the run would measure the harness, not the")
            print("!! assistant.  Fix the cookie before believing any number.")
            print("")
        elif signed_in:
            print(f"asking as {signed_in}")

    results: list[dict[str, Any]] = []
    started = time.time()
    for index, entry in enumerate(questions, 1):
        question = str(entry.get("question") or "")
        answer: dict[str, Any] = {}
        verdict = "failed"
        text = ""
        missing: list[str] = []
        # A timeout is not a refusal and not a wrong answer.  It is the
        # run failing, and it must be retried rather than scored: the
        # first coverage run refused four questions that the assistant
        # answers in five seconds, and the reason was a slow model call
        # that ran past the harness's own timeout.
        for attempt in range(1, args.attempts + 1):
            try:
                answer = ask(args.base, cookie, question)
                verdict = judge(entry, answer)
                text = str(answer.get("answer") or "")
                missing = [
                    word
                    for word in (entry.get("expected_keywords") or [])
                    if _ascii_digits(str(word).lower())
                    not in _ascii_digits(text.lower())
                ]
            except urllib.error.HTTPError as error:
                answer = {}
                verdict = "failed"
                text = f"HTTP {error.code}"
                missing = []
            except Exception as error:  # noqa: BLE001 - one bad question is not the run
                answer = {}
                verdict = "failed"
                text = str(error)[:200]
                missing = []
            if verdict != "failed":
                break
            if attempt < args.attempts:
                print(
                    f"     {entry.get('id','')} attempt {attempt} failed "
                    f"({text[:60]}), retrying",
                    flush=True,
                )
                time.sleep(2.0 * attempt)
        results.append(
            {
                "id": entry.get("id", ""),
                "question": question,
                "category": entry.get("category", ""),
                "source": entry.get("source", ""),
                "answerable": bool(entry.get("answerable", True)),
                "expected_keywords": list(entry.get("expected_keywords") or []),
                "verdict": verdict,
                "missing_keywords": missing,
                "answer": text[:600],
                "refused": bool(answer.get("refused")),
                "failed": bool(answer.get("failed")),
                # The sources, with their authorities, so that the report
                # can be judged again without asking the model anything
                # else: a run is a set of answers, and the judging is
                # a reading of them.
                "sources": [
                    {
                        "label": str(item.get("label") or ""),
                        "authority": str(item.get("authority") or ""),
                        "document": str(item.get("document") or ""),
                    }
                    for item in (answer.get("sources") or [])
                ],
            }
        )
        print(
            f"{index:>3}/{len(questions)}  {entry.get('id',''):<5} "
            f"{verdict:<8} {question[:60]}",
            flush=True,
        )

    report = {
        "base": args.base,
        "catalogue": args.catalogue,
        "elapsed_seconds": round(time.time() - started, 1),
        "results": results,
    }
    if args.merge and REPORT_PATH.exists():
        # A run of a few questions, merged into the report of the run
        # before it.  A question can be asked again -- the model is not
        # the same every time, and a web question needs longer than the
        # harness first allowed -- and the other seventy-one answers
        # are still the answers they were.
        previous = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
        old = {str(item.get("id")): item for item in previous.get("results") or []}
        for item in results:
            old[str(item.get("id"))] = item
        merged = list(old.values())
        merged.sort(key=lambda item: str(item.get("id")))
        report["results"] = merged
        report["merged_into"] = str(REPORT_PATH)
    REPORT_PATH.write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # -- the summary --------------------------------------------------
    print_summary(results, REPORT_PATH)
    return 0


def print_summary(results: list[dict[str, Any]], report_path: Path) -> None:
    """What the run did, and what it means.

    The same summary for a run and for a run judged again, so that the
    two can be compared without guessing at the difference.
    """

    by_category: dict[str, dict[str, int]] = {}
    for item in results:
        counts = by_category.setdefault(item["category"], {})
        counts[item["verdict"]] = counts.get(item["verdict"], 0) + 1

    answered = sum(1 for r in results if r["verdict"] == "answered")
    refused = sum(1 for r in results if r["verdict"] == "refused")
    wrong = sum(1 for r in results if r["verdict"] == "wrong")
    failed = sum(1 for r in results if r["verdict"] == "failed")
    missing = sum(1 for r in results if r["missing_keywords"])

    # -- what actually counts as a pass -------------------------------
    #
    # The catalogue says whether each question *can* be answered, and the
    # pass depends on that.  A refusal is the right answer to a question
    # whose answer is not there -- but it is the wrong answer to a
    # question whose answer *is* there, and counting it as a pass hid
    # every one of those gaps.
    #
    # The first run reported "65 correct out of 72" while 36 questions
    # were refused.  Most of those refusals were on questions the record
    # or the corpus could answer.  The number was not wrong about what
    # happened; it was wrong about what should have happened.
    passed = 0
    honest_refusals = 0
    missed = 0
    for item in results:
        answerable = bool(item.get("answerable", True))
        verdict = item["verdict"]
        if verdict == "failed":
            missed += 1
            continue
        if verdict == "refused":
            if answerable:
                # The answer was there and was not given.
                missed += 1
            else:
                passed += 1
                honest_refusals += 1
            continue
        if verdict == "wrong":
            missed += 1
            continue
        # "answered" -- but an answer that is missing the words it was
        # supposed to contain is not an answer.
        if item["missing_keywords"] and answerable:
            missed += 1
            continue
        if not answerable:
            # It answered a question that has no answer in the sources.
            missed += 1
            continue
        passed += 1

    print("")
    print("-- by category --")
    for category in sorted(by_category):
        counts = by_category[category]
        total = sum(counts.values())
        print(
            f"  {category:<26} {total:>3}  "
            + "  ".join(f"{k}={v}" for k, v in sorted(counts.items()))
        )

    print("")
    print(f"questions run            : {len(results)}")
    print(f"answered                : {answered}")
    print(f"refused                 : {refused}")
    print(f"wrong source            : {wrong}")
    print(f"could not run           : {failed}")
    print(f"missing expected keyword: {missing}")

    # A run in which the model backend could not answer is **not a
    # measurement**.  It happened: the free-tier quota ran out in the
    # middle of a run, the provider fell back to the extractive
    # answerer, and every question from that point on came back as a
    # refusal -- 31 of them -- and the run was scored as 57 out of 72
    # instead of being thrown away.
    if failed:
        print("")
        print(
            f"!! {failed} of {len(results)} questions could not be run.  This "
            "run is NOT a measurement of the assistant: the backend failed, "
            "and a failure is not a refusal."
        )
    elif refused > len(results) // 2:
        print("")
        print(
            f"!! {refused} of {len(results)} questions were refused.  A run "
            "in which most questions are refused is usually a backend that "
            "has stopped answering -- check that the model is reachable "
            "before believing this number."
        )
    print("")
    print(f"passed                  : {passed}")
    print(f"  of which honest refusals (the answer is not there): {honest_refusals}")
    print(f"missed (could be answered, was not): {missed}")
    print(f"PASS RATE               : {passed}/{len(results)}")
    print("")
    print(f"report: {report_path}")


if __name__ == "__main__":
    sys.exit(main())
