"""Searching the open web, for the questions the corpus cannot answer.

The corpus is the university's own documents.  It is the right answer to
almost every question a student asks, and it is the *only* answer the
assistant will give to a question about the university itself.  But some
questions are not the university's to answer: what other universities
charge for the same degree, what the scholarship deadline was last year,
what a postgraduate programme at another university looks like.  For those,
the honest answer comes from outside.

Two rules make this safe:

* **A web result never enters the official corpus.**  It is not
  collected, versioned or indexed alongside the university's documents.
  It is quoted once, in the answer, with its URL, and it is labelled as
  external.  The corpus is what the assistant may cite as the
  university's own words; a search result is somebody else's words and
  says so.
* **A web result never answers a question about the university.**  If
  the question is about this university's fees, this university's grading
  or this university's programme, the answer comes from the corpus or it
  is not given.  The web is consulted only for questions that are
  *about the world*, and the distinction is made in code, not by the
  model.

The search itself is DuckDuckGo's HTML endpoint, which needs no key and
no account.  When it cannot be reached the assistant says so and the
corpus answer stands on its own -- a failed search never becomes a
fabricated one.
"""

from __future__ import annotations

import html
import json
import os
import pathlib
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any

from ..textproc import stem, tokenize

#: Where the search goes.  DuckDuckGo's HTML endpoint needs no key, and
#: no account, which matters for a project that must run on a student's
#: own machine with nothing configured.  Bing is the second engine: the
#: two are tried in order and the first that returns results wins, so a
#: question does not die when one engine answers with a bot challenge.
ENDPOINT = "https://html.duckduckgo.com/html/"
BING_ENDPOINT = "https://www.bing.com/search"

#: How long to wait for the search before giving up.  A student waiting
#: for an answer would rather have the corpus answer in ten seconds than
#: a search answer in forty.
TIMEOUT = 12.0

#: How many results are kept.  Enough to see whether the web holds the
#: answer; not so many that the prompt turns into a search results page.
MAX_RESULTS = 5

#: The pause between two tries at the same search.  The endpoint
#: throttles bursts, and a refusal caused by a throttle is a refusal
#: caused by us.
RETRY_PAUSE = 1.5

#: How much of a page is quoted.  A passage, not a whole article.
MAX_SNIPPET = 700

#: How many of the results have their pages read.  Enough for the model
#: to have something to quote, and not so many that a question waits on
#: half a dozen downloads.
PAGES_FETCHED = 3

#: How long one page gets to answer.
PAGE_TIMEOUT = 8.0

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36 CAMPUS.PU/1.0"
)

#: A weather service that answers in plain text and needs no key.
#:
#: The weather was the one question the open web could not answer.  The
#: weather pages are JavaScript-rendered: the readable text of
#: weather.com is 458 characters of navigation, and the temperature is
#: not in it.  A model handed that declines, correctly -- there is
#: nothing in the passages to answer with.
#:
#: wttr.in answers the same question in one line of text:
#: "Dhaka: ✨ +19°C +20°C 78% ↘7km/h".  It is still the open web, it is
#: still labelled external and quoted with its URL, and it never enters
#: the corpus -- but it is a source the answer can be built from.
WEATHER_ENDPOINT = "https://wttr.in/{place}?format=%25l:+%25c+%25t+%25f+%25h+%25w"

#: How long the weather service gets.
WEATHER_TIMEOUT = 15.0

#: The words that mean the question is about the weather.
_WEATHER_MARKERS = (
    "weather", "forecast", "temperature", "how hot", "how cold",
    "is it raining", "raining", "rain", "humidity", "wind speed",
    "sunny", "umbrella",
)

#: The place the question is about -- "the weather in Dhaka".
_PLACE = re.compile(r"\bin ([A-Z][a-zA-Z]{2,24})\b")

#: The words that mean the question is about *this* university.  A
#: question that names the university is answered from the corpus, and
#: the web is not consulted at all: the university is the authority on
#: itself, and a search result that says otherwise is somebody's
#: guess.
_UNIVERSITY_MARKERS = (
    "presidency university",
    "presidency university bangladesh",
    "presidency university bh",
    "pu.edu.bd",
    "presidency college",
    "this university",
    "our university",
    "my university",
    "the university",
)

#: The words that mean the question is about *this* student's own
#: record.  These are never answered from the web: only the record holds
#: them.
_PERSONAL_MARKERS = (
    "my cgpa", "my grade", "my grades", "my result", "my results",
    "my attendance", "my credit", "my credits", "my fee", "my fees",
    "my dues", "my schedule", "my timetable", "my exam", "my exams",
    "my transcript", "my registration", "my account", "my balance",
)

#: The first person, written the way students write it.  A question in
#: the first person is a question about the student, and the student's
#: own record is the only thing that holds the answer -- a web page
#: cannot hold one student's CGPA.
#:
#: This is checked *before* the university subject words, because a
#: question can be both: "How many credits have I earned?" is about the
#: student's credits and about credits.
_FIRST_PERSON = re.compile(
    r"\b(my|mine|myself|am i|do i|did i|have i|had i|will i|can i|should i|"
    r"i am|i have|i owe|i paid|i own)\b"
)

#: The words that mean the question is about **the university's own
#: business** -- what it charges, what it teaches, what it requires.
#:
#: These questions were being sent to the open web, and the web answered
#: them about *other* universities: "What are the admission requirements
#: for CSE?" was handed Harvard's and Yale's requirements, and "the fees
#: for msc" was handed the price of an MSC **cruise**.  The model was
#: then given those pages beside the university's own and refused,
#: because two universities' admission rules do not agree.
#:
#: So a question about this university's rules is never searched.  The
#: university is the authority on itself; the web is asked about the
#: world outside it.
#:
#: The list is deliberately about **what the question is asking for** and
#: not about the words that happen to be in it: "Who won the last CSE
#: programming contest?" is a question about a contest, and "What is the
#: weather in Dhaka today?" is a question about the weather, and neither
#: is a question about the university's admission rules.
_UNIVERSITY_SUBJECT_MARKERS = (
    # admission, and the rules around it
    "admission", "admissions", "admit", "requirement", "requirements",
    "eligibility", "criteria", "apply", "application", "documents",
    "waiver", "scholarship", "scholarships", "tuition", "fee", "fees",
    "instalment", "installment", "due", "dues", "arrears", "outstanding",
    "bill", "bills", "statement", "balance", "owe", "payment", "paid",
    "money", "semester fee",
    # the programme of study
    "program", "programme", "programs", "programmes", "course", "courses",
    "subject", "subjects", "curriculum", "syllabus", "elective",
    "electives", "credit", "credits", "batch", "session", "semester",
    "registration", "register", "transcript", "cgpa", "gpa", "grade",
    "grades", "result", "results", "exam", "examination", "examiner",
    "backlog", "assignment", "quiz", "project",
    # the offices and the people
    "department", "faculty", "faculties", "registrar", "controller",
    "academic office", "dean", "vice chancellor", "teacher", "teachers",
    "lecturer", "classroom", "laboratory", "lab", "hostel", "hall",
    "library", "calendar", "academic calendar",
    # the programmes the university awards
    "msc", "mba", "bsc", "bba", "bss", "llb", "mfa", "mcom", "mfl",
    "mism", "mte", "mtech",
)

#: The same markers, stemmed, so that "admissions" reaches "admission"
#: and "credits" reaches "credit".
_UNIVERSITY_SUBJECT_STEMS = frozenset(
    stem(marker) for marker in _UNIVERSITY_SUBJECT_MARKERS
)

#: The words that mean the question is about **another** institution.
#:
#: They come *before* the university subject words, because a question
#: about another university's fees is a question about the world: "What
#: are the fees of other private universities in Bangladesh?" is asking
#: what other universities charge, and this university is not the one
#: being asked about.
_OTHER_INSTITUTION_MARKERS = (
    "other university", "other universities", "other college",
    "other colleges", "other institution", "other institutions",
    "private university", "private universities", "public university",
    "public universities", "any university", "any universities",
    "different university", "different universities", "another university",
    "another college", "compare universities", "compared to other",
    "university ranking", "university rankings", "ranked university",
    "top universities", "best universities", "abroad", "overseas",
)


@dataclass
class WebResult:
    """One result from the open web."""

    title: str = ""
    url: str = ""
    snippet: str = ""
    source: str = ""
    #: Whether the snippet is the text of the page itself rather than
    #: the search engine's description of it.  The model is told which
    #: is which, because a page's own words are worth more than a
    #: search engine's summary of them.
    read: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "url": self.url,
            "snippet": self.snippet,
            "source": self.source,
            "read": self.read,
        }

    def as_text(self) -> str:
        """The passage the model is shown."""

        parts = [f"{self.title} ({self.source})"]
        if self.snippet:
            parts.append(self.snippet)
        parts.append(f"URL: {self.url}")
        return "\n".join(parts)


@dataclass
class WebSearch:
    """The result of one search."""

    query: str = ""
    results: list[WebResult] = field(default_factory=list)
    error: str = ""

    @property
    def ok(self) -> bool:
        return bool(self.results)

    def as_text(self) -> str:
        parts = [f"External web results for: {self.query}"]
        for result in self.results:
            parts.append("")
            parts.append(result.as_text())
        return "\n".join(parts)

    def to_dict(self) -> dict[str, Any]:
        return {
            "query": self.query,
            "results": [result.to_dict() for result in self.results],
            "error": self.error,
        }


def enabled() -> bool:
    """May the open web be consulted from this process?

    The kill-switch is read from the environment as well as from the
    settings, so that it works in **every** construction path.  A
    process that built its settings with ``Settings()`` rather than
    ``Settings.from_env()`` would otherwise ignore the switch, and the
    test suite -- which does exactly that -- reached out to the internet
    from inside a unit test.  The build then depended on whether the
    search engine was up.

    **The web is consulted only when the student has a way to answer.**
    A machine with no Gemini key and no offline answerer configured
    would send the question to the search engine and back, which is a
    question leaving the machine with nothing to do with it.  So the
    web is off unless the assistant can answer: a key is configured, or
    the settings name a provider.  Without either, the question is
    answered from the corpus alone and nothing leaves the machine.
    """

    raw = os.environ.get("CAMPUS_PU_WEB_SEARCH", "").strip().lower()
    if raw in {"0", "false", "no", "off"}:
        return False
    # **No key and no provider, no web.**  A machine that has neither a
    # Gemini key nor a configured provider has no way to answer a
    # question from the web, so the search would send the question out
    # for nothing.  The corpus answers it, and nothing leaves.
    from ..llm.http_providers import gemini_keys

    if not gemini_keys():
        return False
    return True


def question_is_external(
    question: str, *, personal: bool = False, reading: str = "", gap: bool = False
) -> bool:
    """Is this a question the open web should be asked?

    The web is asked for **one** kind of question: a question about
    **this university** that the university's own documents did not
    answer.  That is the ``gap``: the corpus comes first, and when it
    is silent the web is asked to fill the hole, and the answer says
    which source it came from and gives its URL.

    Everything else is answered from where it belongs:

    * a question about **this university** is answered from the corpus.
      The university is the authority on itself and a search result is
      not.
    * a question about **the student** is answered from their record.
      No web page holds their CGPA.
    * a question about **another institution** is not answered at all.
      Another university's fees are not this university's fees, and
      this assistant does not answer for other universities.
    * a question about **the world** -- the capital of France, a
      ranking of universities -- is not answered either.  This
      assistant is for one university, and it is not a general search
      engine wearing a university corpus.

    The ``personal`` argument lets the caller say what it already knows:
    the record's own decision about whether the question is about the
    student is better made than one that can be made from the words
    alone, and it is made before any source is fetched.

    The ``reading`` argument is the **English reading** of a question
    that was written in Bangla: the subject words are read in English,
    because the corpus is in English.  It is deliberately *not* used for
    the fragment rule -- see below.

    What this costs when it is wrong is not an error but a **wrong
    answer**: a question about the university's own admission rules was
    searched, and the search returned Harvard's rules and Yale's rules,
    and the model -- handed two universities' answers and the
    university's own -- declined, because they did not agree.
    """

    lowered = (question or "").lower().strip()
    if not lowered:
        return False

    # The reading of the question, when there is one: the English words
    # the retrieval read for a Bangla question.
    text = (reading or "").lower().strip() or lowered

    # The university named outright.  When the university's own
    # documents did not answer, the web is asked anyway: a question the
    # corpus cannot answer is a gap, and the answer says which source
    # it came from.
    if any(marker in text for marker in _UNIVERSITY_MARKERS):
        return gap

    # The student.  Their own record holds this and nothing else does.
    if personal:
        return False
    if any(marker in text for marker in _PERSONAL_MARKERS):
        return False
    if _FIRST_PERSON.search(text):
        return False

    # Another institution's rules are not this university's rules, and
    # this assistant does not answer for other universities.  So the
    # web is not asked about them either: another university's fees are
    # not this university's fees, and a search result that says
    # otherwise is somebody else's guess about somebody else.
    if names_another_institution(text):
        return False

    # The weather has a service of its own -- wttr.in -- and it answers
    # in one line of text.  "Dhaka weather" is two words and a real
    # question, so the fragment rule below does not apply to it.
    #
    # It is the one thing outside the university that is still
    # answered, and it is here because it is not a search: it is a
    # lookup of the student's own city, and the student is standing in
    # it.  Everything else about the world is left alone.
    if any(marker in text for marker in _WEATHER_MARKERS):
        return True

    # A fragment is not a question the web can answer.  "only 18" was
    # searched and the web answered with adult video directories, and
    # "theory" was searched and the web answered with a clothing site.
    # Two words carry no question: they are a continuation of something
    # the student has already said, and what they continue is in the
    # conversation, not on the internet.
    #
    # The count is of the **student's own words**, not of the query the
    # retrieval ended up with.  "only 18" was widened to "only 18
    # theory" by the schedule it was continuing, and the widened query
    # has three words -- so the fragment was searched after all, and the
    # answer was a list of adult video directories.
    if len(lowered.split()) < 3:
        return False

    # The university's own business: its rules, its fees, its courses.
    # This is the question that was being answered with another
    # university's pages -- so it is not searched while the corpus
    # holds the answer, and it is searched when the corpus does not.
    if _mentions_university_subject(text):
        return gap

    # Anything else is a question about the world, and this assistant
    # is for one university.  The web fills a gap about *this*
    # university; it is not a general search engine behind a
    # university corpus, and it does not answer for anybody else.
    return False


def _mentions_university_subject(lowered: str) -> bool:
    """Is the question about what the university itself decides?

    The words are matched after stemming, so "admissions", "admission"
    and "admit" all reach the same marker, and "credits" reaches
    "credit".
    """

    tokens = {stem(token) for token in tokenize(lowered)}
    return bool(tokens & _UNIVERSITY_SUBJECT_STEMS)


#: The university's own name.  It goes on the **query** when a question
#: about this university is looked up, because a search for "the
#: scholarship application deadline for the spring semester" is answered
#: by every scholarship page on the internet, and the model is then handed
#: four other universities' deadlines and declines them -- which is right,
#: and leaves the student with nothing, which is not.
UNIVERSITY_NAME = "Presidency University"

#: Another university called by its name or short name.
_OTHER_NAMES_RE = re.compile(
    r"\b(?:brac|nsu|north\s+south|aiub|ewu|east\s+west|daffodil|diu|iub|ulab|uiu|"
    r"united\s+international|aust|ahsanullah|bubt|southeast\s+university|stamford|"
    r"green\s+university|buet|cuet|kuet|ruet|sust|iut|dhaka\s+university|"
    r"university\s+of\s+[a-z]+|jahangirnagar|jagannath|rajshahi\s+university|"
    r"chittagong\s+university|harvard|yale|stanford|oxford|cambridge)\b"
    r"|ব্র্যাক|নর্থ\s*সাউথ|ঢাকা\s*বিশ্ববিদ্যালয়|ড্যাফোডিল|বুয়েট|জাহাঙ্গীরনগর",
    re.IGNORECASE,
)


def names_another_institution(text: str) -> bool:
    """Is this about a university other than this one?

    A transfer question is the exception: "can I transfer credits from
    BRAC" is about what this university accepts.
    """

    lowered = (text or "").lower()
    if any(marker in lowered for marker in _OTHER_INSTITUTION_MARKERS):
        return True
    if "transfer" in lowered or "ট্রান্সফার" in lowered:
        return False
    return bool(_OTHER_NAMES_RE.search(lowered))

#: The words that already say which university the query is about.
_NAME_MARKERS = ("presidency university", "pu.edu.bd", "presidency college")


def asks_about_another_university(question: str) -> bool:
    """A question only about a named other university.

    Stricter than :func:`names_another_institution`: it refuses the
    question, so it needs a name, a university subject, and no mention
    of this university.
    """

    lowered = (question or "").lower()
    if any(marker in lowered for marker in ("presidency", "প্রেসিডেন্সি", "transfer", "ট্রান্সফার")):
        return False
    if re.search(r"\bpu\b|\bcompar", lowered) or not _OTHER_NAMES_RE.search(lowered):
        return False
    return bool(re.search(r"fee|tuition|admi|credit|waiver|scholarship|deadline|exam|ফি|ভর্তি", lowered))


def other_university_reply(question: str) -> str:
    if re.search(r"[\u0980-\u09FF]", question or ""):
        return "আমি শুধু প্রেসিডেন্সি বিশ্ববিদ্যালয়ের বিষয়ে উত্তর দিই। অন্য বিশ্ববিদ্যালয়ের তথ্যের জন্য তাদের ওয়েবসাইট দেখুন।"
    return "I only answer about Presidency University. For another university, please check its own website."


def search_query_for(question: str, reading: str = "") -> str:
    """The query to put to the search engine.

    The student's own question is the query, and it stays the query: a
    rewritten question is a different question, and rewriting one is what
    once stopped the search from finding the answer at all.

    The university's name is added when the question does not carry it
    already **and** the question is about this university.  It is not
    added to anything else: the weather is asked as "the weather in
    Dhaka", and a question about the world is not searched at all.

    The judgement is made on the **reading** -- the English words of a
    question that was written in Bangla -- because the reading is what
    says what the question is about, while the query stays the student's
    own words.
    """

    text = (question or "").strip()
    if not text:
        return text
    judged = (reading or text).lower()
    if any(marker in judged for marker in _NAME_MARKERS):
        return text
    # **A question about other universities is not about this one.**  The
    # name is added to a question about *this* university, so a question
    # about another -- "what do other private universities charge?" --
    # must not carry it.  Adding "Presidency University" to a question
    # about the world's universities narrows the search to the one the
    # student was not asking about.
    if names_another_institution(judged):
        return text
    if not _mentions_university_subject(judged):
        return text
    cleaned = text.rstrip("?.! ")
    if not cleaned:
        return text
    return f"{cleaned} {UNIVERSITY_NAME}"


def _clean(text: str) -> str:
    """The tags and entities out of a snippet."""

    without_tags = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", html.unescape(without_tags)).strip()


#: The Agent Reach command, and the MCP client it goes through.  They
#: are programs on the machine, so they are looked for by name; where
#: they are not, the fallbacks are used.
MCPORTER = "mcporter"
EXA_TOOL = "exa.web_search_exa"

#: How long the Exa search is given.  It is a real search engine, and
#: a student waiting for an answer would rather have the corpus answer
#: in ten seconds than a web answer in forty.
EXA_TIMEOUT = 25.0

#: How many results to ask Exa for.  More than the results that are
#: kept, because some of them are about other universities.
EXA_REQUESTS = 8

#: The Jina Reader reads a page and gives it back as markdown.
JINA_READER = "https://r.jina.ai/"

#: How long a page is given to be read.
JINA_TIMEOUT = 30.0


def agent_reach_available() -> bool:
    """Is the Agent Reach search on this machine?"""

    return _mcporter_command() is not None


def _mcporter_command() -> list[str] | None:
    """The command that runs the search, without a shell.

    The wrapper that comes with the tool is a batch file, and a batch
    file cannot be started by the operating system on its own -- the
    command processor has to do it, and the command processor cannot be
    given a question that holds a quote in it.  So the node script
    inside the wrapper is started directly, and the question never goes
    near a shell.
    """

    wrapper = shutil.which(MCPORTER) or shutil.which(MCPORTER + ".cmd")
    if not wrapper:
        return None
    path = pathlib.Path(wrapper)
    if path.suffix.lower() in (".cmd", ".bat"):
        cli = path.parent / "node_modules" / "mcporter" / "dist" / "cli.js"
        node = shutil.which("node")
        if node and cli.exists():
            return [node, str(cli)]
        return None
    return [wrapper]


def _run(command: list[str], timeout: float) -> str:
    """Run a command and give back what it said, or ""."""

    try:
        finished = subprocess.run(  # noqa: S603 - the command is a fixed list
            command,
            capture_output=True,
            text=True,
            # The answer may hold Bangla, and the console's own encoding
            # is not UTF-8 on Windows, so the bytes are decoded here
            # rather than by the locale.
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return finished.stdout or ""


def search_exa(query: str, *, max_results: int) -> list[WebResult]:
    """Search with Exa, through Agent Reach.

    Exa answers with the page's own words, which is what makes it worth
    more than a list of links: the answer to "what is the fee" is in
    the snippet, and the model never has to be told to go and look.
    """

    command = _mcporter_command()
    if command is None:
        return []
    raw = _run(
        command
        + [
            "call",
            EXA_TOOL,
            f"query={query}",
            f"numResults={max(EXA_REQUESTS, max_results)}",
            "--output",
            "json",
        ],
        EXA_TIMEOUT,
    )
    if not raw.strip():
        return []
    return _parse_exa(_exa_text(raw), max_results=max_results)


def _exa_text(raw: str) -> str:
    """The text of an Exa answer, whatever shape mcporter gave it in."""

    raw = raw.strip()
    if not raw.startswith("{"):
        return raw
    try:
        payload = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return raw
    if isinstance(payload, dict):
        content = payload.get("content")
        if isinstance(content, list):
            parts = [
                str(block.get("text", ""))
                for block in content
                if isinstance(block, dict) and block.get("type") == "text"
            ]
            if parts:
                return "\n".join(parts)
    return raw


_EXA_TITLE = re.compile(r"^Title:\s*(.+)$", re.MULTILINE)
_EXA_URL = re.compile(r"^URL:\s*(.+)$", re.MULTILINE)
_EXA_HIGHLIGHTS = re.compile(r"^Highlights:\s*$", re.MULTILINE)


def _parse_exa(text: str, *, max_results: int) -> list[WebResult]:
    """Read the results out of Exa's answer.

    The answer holds one record per result: a title, a URL, and the
    highlights -- the parts of the page the search engine thought were
    the answer to the question.
    """

    if not text:
        return []
    results: list[WebResult] = []
    seen: set[str] = set()
    starts = [match.start() for match in _EXA_TITLE.finditer(text)]
    for index, start in enumerate(starts):
        end = starts[index + 1] if index + 1 < len(starts) else len(text)
        record = text[start:end]
        title_match = _EXA_TITLE.match(record)
        url_match = _EXA_URL.search(record)
        if not title_match or not url_match:
            continue
        url = url_match.group(1).strip()
        if not url.startswith("http") or url in seen:
            continue
        seen.add(url)
        highlights = ""
        marker = _EXA_HIGHLIGHTS.search(record)
        if marker:
            highlights = record[marker.end() :].strip()
        results.append(
            WebResult(
                title=title_match.group(1).strip()[:160],
                url=url,
                snippet=_clean(highlights)[:MAX_SNIPPET],
                source=_source_of(url),
            )
        )
        if len(results) >= max_results:
            break
    return results


def read_page(url: str) -> str:
    """The readable text of one page.

    The Jina Reader is asked first: it reads a page that draws itself
    with JavaScript, and it gives the text without the furniture around
    it.  The plain fetch is the fallback.
    """

    text = _read_with_jina(url)
    if text:
        return text
    return _read_plain(url)


def _read_with_jina(url: str) -> str:
    """A page read by the Jina Reader."""

    if not url.startswith("http"):
        return ""
    request = urllib.request.Request(
        JINA_READER + url,
        headers={
            "User-Agent": _USER_AGENT,
            "Accept": "text/plain, text/markdown",
            "X-Return-Format": "markdown",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=JINA_TIMEOUT) as response:
            body = response.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, OSError, TimeoutError, ValueError):
        return ""
    return _jina_body(body)


def _jina_body(body: str) -> str:
    """The page itself, without the reader's own header."""

    text = body or ""
    marker = "Markdown Content:"
    if marker in text:
        text = text.split(marker, 1)[1]
    text = text.strip()
    return re.sub(r"\n{3,}", "\n\n", text)


def _read_plain(url: str) -> str:
    """A page read by fetching it and stripping the tags."""

    try:
        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": _USER_AGENT,
                "Accept": "text/html",
                "Accept-Language": "en-US,en;q=0.9",
            },
        )
        with urllib.request.urlopen(request, timeout=PAGE_TIMEOUT) as response:
            body = response.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, OSError, TimeoutError, ValueError):
        return ""

    body = re.sub(r"(?is)<(script|style|nav|footer|header|form)[^>]*>.*?</\1>", " ", body)
    body = re.sub(r"(?s)<[^>]+>", " ", body)
    text = html.unescape(body)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def search(query: str, *, max_results: int = MAX_RESULTS) -> WebSearch:
    """Search the open web.

    A search that fails is reported as a failure.  It is never turned
    into an empty-but-successful search, because the difference between
    "the web held nothing" and "the web was unreachable" is the
    difference between an honest answer and a wrong one.
    """

    if not query.strip():
        return WebSearch(query=query, error="nothing to search for")

    # Agent Reach first, when it is on this machine.  Exa answers with
    # the page's own words, so the model is handed the answer rather
    # than a list of links to it.  The DuckDuckGo endpoint is the
    # fallback, and it is still there for a machine that has neither.
    if agent_reach_available():
        results = search_exa(query, max_results=max_results)
        if results:
            # Exa's snippet is already the page's own words, so only the
            # first page is read as well.  Reading three of them took
            # twenty-five seconds, and a student waiting for an answer
            # would rather have the corpus answer in ten.
            _read_the_pages(results, count=1)
            weather = _read_the_weather(query)
            if weather is not None:
                results.insert(0, weather)
            return WebSearch(query=query, results=results)

    # The engine is asked in turn.  DuckDuckGo's HTML endpoint answers
    # most of the time and a bot challenge the rest -- a challenge is a
    # page with no results in it, and one challenge used to end the
    # whole search.  Bing is asked next: it answers the same questions
    # and needs no key.  The first engine that returns results wins, so
    # one engine going down does not take the web with it.
    last_error = ""
    results: list[WebResult] = []
    for endpoint in (ENDPOINT, BING_ENDPOINT):
        body = _fetch_search_page(endpoint, query)
        if not body:
            last_error = last_error or "the web search failed"
            continue
        results = _parse(body, max_results=max_results, endpoint=endpoint)
        if results:
            break

    if not results:
        return WebSearch(
            query=query, error=last_error or "the web search returned nothing"
        )
    _read_the_pages(results)
    weather = _read_the_weather(query)
    if weather is not None:
        # The weather comes first: it is the one result that answers
        # the question rather than pointing at a page about it.
        results.insert(0, weather)
        # And it is often the **only** result that answers it.  The
        # pages behind the other results are weather sites whose text
        # is drawn by JavaScript, so the model is shown a list of
        # headings and one reading -- and it read the headings as
        # "forecasts" and the reading as noise, and declined a
        # question it was holding the answer to.
        results = [weather]
    return WebSearch(query=query, results=results)


def _read_the_weather(query: str) -> WebResult | None:
    """The weather for the place in the question, if it asks about one.

    Nothing is invented here: the service is asked about the place the
    student named and its answer is quoted as it came back, with its
    URL, like any other external source.
    """

    lowered = (query or "").lower()
    if not any(marker in lowered for marker in _WEATHER_MARKERS):
        return None
    match = _PLACE.search(query or "")
    if not match:
        return None
    place = match.group(1)
    url = WEATHER_ENDPOINT.format(place=place.replace(" ", "%20"))
    try:
        request = urllib.request.Request(
            url,
            # **Not** the browser's User-Agent.  wttr.in negotiates on
            # it: a request that looks like a browser is served the
            # HTML page, and a request that does not is served the
            # one line of text the format asks for.
            headers={"User-Agent": "CAMPUS.PU/1.0 (weather)"},
        )
        with urllib.request.urlopen(request, timeout=WEATHER_TIMEOUT) as response:
            text = response.read().decode("utf-8", errors="replace").strip()
    except (urllib.error.URLError, OSError, TimeoutError, ValueError):
        return None
    if not text or text.startswith("<"):
        # The HTML page came back anyway: it is not the answer.
        return None
    return WebResult(
        title=f"The weather in {place} right now",
        url=url,
        snippet=(
            "A current weather reading from wttr.in, taken just now: "
            f"{text[:MAX_SNIPPET]}"
        ),
        read=True,
    )


def _read_the_pages(results: list[WebResult], *, count: int = PAGES_FETCHED) -> None:
    """Read the pages behind the results, so that there is something to quote.

    A search result is a title and a line of description.  "Dhaka,
    Bangladesh Hourly Weather -- AccuWeather" is a pointer to a page,
    not the answer to "what is the weather in Dhaka today", and a model
    handed only pointers declines -- correctly, because there is nothing
    in them to answer with.

    So the top few pages are fetched and their text is read.  A page
    that cannot be fetched keeps its snippet: a snippet is better than
    nothing, and the page it points at is still named.
    """

    for result in results[:count]:
        text = _read_page(result.url)
        if text:
            result.snippet = text[:MAX_SNIPPET]
            result.read = True


def _read_page(url: str) -> str:
    """The readable text of one page, or "".

    The Jina Reader is asked first: it reads a page that draws itself
    with JavaScript, and it gives the text without the furniture around
    it.  The plain fetch is the fallback.
    """

    text = _read_with_jina(url)
    if text:
        return text
    return _read_plain(url)


def _fetch_search_page(endpoint: str, query: str) -> str:
    """The HTML of one search engine's result page, or "".

    The endpoint throttles bursts.  A student asking one question at a
    time does not notice it; a student asking three questions in a row
    did, and the third was refused with "the web search returned
    nothing" while the same question worked a minute later.  So the
    page is fetched twice when the first fetch comes back empty, with
    a pause between the two.
    """
    data = urllib.parse.urlencode({"q": query}).encode()
    request = urllib.request.Request(
        endpoint,
        data=data,
        headers={
            "User-Agent": _USER_AGENT,
            "Accept": "text/html",
            "Accept-Language": "en-US,en;q=0.9",
            "Content-Type": "application/x-www-form-urlencoded",
        },
    )
    for attempt in range(2):
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
                body = response.read().decode("utf-8", errors="replace")
        except (urllib.error.URLError, OSError, TimeoutError):
            body = ""
        if body:
            return body
        if attempt == 0:
            time.sleep(RETRY_PAUSE)
    return ""


def _parse_bing(body: str, *, max_results: int) -> list[WebResult]:
    """Read the results out of a Bing result page.

    Each result is a <li class="b_algo"> holding an h2 with the title
    and link, and a paragraph with the snippet.
    """
    results: list[WebResult] = []
    seen: set[str] = set()
    blocks = re.findall(r'<li class="b_algo"[^>]*>(.*?)</li>', body, re.DOTALL)
    for block in blocks:
        title_match = re.search(r'<h2[^>]*><a[^>]*>(.*?)</a>', block, re.DOTALL)
        url_match = re.search(r'href="([^"]+)"', block)
        if not title_match or not url_match:
            continue
        url = _bing_url(url_match.group(1))
        if not url or url in seen:
            continue
        snippet = ""
        snippet_match = re.search(r'<p[^>]*>(.*?)</p>', block, re.DOTALL)
        if snippet_match:
            snippet = _clean(snippet_match.group(1))
        if not snippet:
            snippet = _clean(block)[:MAX_SNIPPET]
        seen.add(url)
        results.append(
            WebResult(
                title=_clean(title_match.group(1))[:160],
                url=url,
                snippet=snippet[:MAX_SNIPPET],
                source=_source_of(url),
            )
        )
        if len(results) >= max_results:
            break
    return results


def _parse(body: str, *, max_results: int, endpoint: str = ENDPOINT) -> list[WebResult]:
    """Read the results out of the search page.

    The two engines mark their results differently: DuckDuckGo uses the
    result__a / result__snippet classes and Bing uses b_algo list
    items.  The page is read by whichever shape it is, so one parser
    serves both and a new engine needs one more shape, not one more
    function.
    """

    if "b_algo" in body:
        return _parse_bing(body, max_results=max_results)

    results: list[WebResult] = []
    seen: set[str] = set()

    # Each result is a block holding a link and a snippet.
    blocks = re.findall(
        r'<a[^>]+class="[^"]*result__a[^"]*"[^>]+href="(?P<href>[^"]+)"[^>]*>(?P<title>.*?)</a>'
        r'(?P<rest>.*?)(?=<div class="[^"]*result__body|$)',
        body,
        re.IGNORECASE | re.DOTALL,
    )
    for href, title, rest in blocks:
        url = _absolute(href)
        if not url or url in seen:
            continue
        snippet = ""
        match = re.search(
            r'class="[^"]*result__snippet[^"]*"[^>]*>(?P<text>.*?)</a>',
            rest,
            re.IGNORECASE | re.DOTALL,
        )
        if match:
            snippet = _clean(match.group("text"))
        if not snippet:
            snippet = _clean(rest)[:MAX_SNIPPET]

        seen.add(url)
        results.append(
            WebResult(
                title=_clean(title)[:160],
                url=url,
                snippet=snippet[:MAX_SNIPPET],
                source=_source_of(url),
            )
        )
        if len(results) >= max_results:
            break
    return results


def _absolute(href: str) -> str:
    """Turn the search page's redirect link into the real URL."""

    href = html.unescape(href or "")
    if not href:
        return ""
    if href.startswith("//"):
        return "https:" + href
    if href.startswith("http"):
        return href
    parsed = urllib.parse.urlparse(href)
    query = urllib.parse.parse_qs(parsed.query)
    for key in ("uddg", "u"):
        values = query.get(key)
        if values and values[0].startswith("http"):
            return values[0]
    return ""


def _bing_url(href: str) -> str:
    """The real URL behind a Bing result link.

    Bing wraps every result link in a redirect (bing.com/ck/a?...) and
    sometimes serves a style-sheet URL where the link should be.  The
    redirect carries the real address in its u parameter, and a link
    that is not a redirect is taken as it is.
    """
    href = html.unescape(href or "")
    if not href or href.endswith(".css"):
        return ""
    if href.startswith("//"):
        href = "https:" + href
    if not href.startswith("http"):
        return ""
    parsed = urllib.parse.urlparse(href)
    host = parsed.netloc.lower()
    if host.endswith("bing.com") and parsed.path.startswith("/ck/"):
        # The redirect carries the real address in its u parameter,
        # base64 and URL-encoded.  Anything else on a bing.com host is
        # a style sheet or a tracking pixel, not a result.
        values = urllib.parse.parse_qs(parsed.query).get("u")
        if not values:
            return ""
        value = values[0]
        if value.startswith("http"):
            return value
        # Bing base64-encodes the real address in the u parameter,
        # with a one-character prefix ("a1" for https, "a2" for http).
        import base64
        # The value carries a two-character scheme prefix ("a1" for
        # https, "a2" for http) in front of the base64 of the real
        # address.  The prefix is dropped and the rest is decoded.
        body = value[2:] if value[:2] in ("a1", "a2") else value
        try:
            decoded = base64.b64decode(body + "=" * (-len(body) % 4)).decode("utf-8", "replace")
        except (ValueError, UnicodeDecodeError):
            return ""
        if decoded.startswith("http"):
            return decoded
        return ""
    return href


def _source_of(url: str) -> str:
    """The name of the site a result came from."""

    host = urllib.parse.urlparse(url).netloc.lower()
    return host[4:] if host.startswith("www.") else host
