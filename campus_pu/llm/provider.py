"""Language-model providers.

CAMPUS.PU answers with Google's Gemini API.  It is the only real
language-model backend: there is no local model server any more, so a
question that needs a model needs a Gemini API key.

Two other providers exist so the system still works on a machine where
no key is configured, and so the test suite never needs a model at all:

    gemini     the real path.  Google's Gemini API, called directly
               over HTTP.  The question and the retrieved passages go
               to Google, so it needs GEMINI_API_KEY.
    extractive a deterministic, offline answerer that quotes the retrieved
               passages.  It cannot hallucinate, because it only ever
               copies corpus text.  It exists so that the grounding
               pipeline can be exercised and tested without a model.

The OpenCode CLI provider is still in this module, because it is useful
while developing, but it is **not** a completion backend and it is never
returned by :func:`build_provider`.  It is an agent: it prepends its
own system prompt and answers "Ready. What would you like me to do?"
instead of the question.  The guard inside it rejects such replies
rather than passing them on as answers.

The provider is deliberately a narrow interface: one method, text in and
text out.  Everything model-specific lives behind it.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Iterator

from ..config import Settings
from ..textproc import content_tokens, sentences, tokenize


class ProviderError(RuntimeError):
    """The model backend could not produce an answer.

    Raised by the streaming path, where there is no result object to
    carry the failure.  A backend failure is an error and not a refusal:
    the two must never be scored the same way.
    """


@dataclass
class LLMResult:
    """The outcome of one generation."""

    text: str = ""
    ok: bool = True
    provider: str = ""
    model: str = ""
    error: str = ""
    elapsed_ms: float = 0.0
    meta: dict[str, Any] = field(default_factory=dict)


class LLMProvider(ABC):
    """One method: prompt in, text out."""

    name: str = "base"

    def __init__(self, model: str = "") -> None:
        self.model = model

    @abstractmethod
    def generate(
        self,
        prompt: str,
        *,
        system: str = "",
        temperature: float = 0.1,
        max_tokens: int = 400,
    ) -> LLMResult:
        ...

    def generate_stream(
        self,
        prompt: str,
        *,
        system: str = "",
        temperature: float = 0.1,
        max_tokens: int = 400,
    ) -> Iterator[str]:
        """Yield the answer as it is produced.

        The default implementation generates the whole answer and yields
        it in one piece.  That is not as good as a real stream, but it
        means every provider works with the streaming surface without
        having to know whether it can stream natively -- and the chat
        interface never has to special-case one.
        """

        result = self.generate(
            prompt,
            system=system,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        if not result.ok:
            raise ProviderError(result.error or "the model backend failed")
        if result.text:
            yield result.text

    def available(self) -> bool:
        return True

    def info(self) -> dict[str, Any]:
        return {"provider": self.name, "model": self.model, "available": self.available()}


# ----------------------------------------------------------------------
# OpenCode CLI
# ----------------------------------------------------------------------

def opencode_executable() -> str:
    """Locate the OpenCode CLI on PATH."""

    for name in ("opencode.cmd", "opencode.exe", "opencode"):
        found = shutil.which(name)
        if found:
            return found
    return ""


def provider_env() -> dict[str, str]:
    """Environment for the OpenCode child process.

    Only variables already present in the current environment are
    forwarded, plus any explicitly named in ``CAMPUS_PU_OPENCODE_ENV`` as
    a JSON object.  CAMPUS.PU never stores a credential of its own.
    """

    env = dict(os.environ)
    extra = os.environ.get("CAMPUS_PU_OPENCODE_ENV", "").strip()
    if extra:
        try:
            parsed = json.loads(extra)
            if isinstance(parsed, dict):
                env.update({str(k): str(v) for k, v in parsed.items()})
        except json.JSONDecodeError:
            pass
    return env


class OpenCodeProvider(LLMProvider):
    """The OpenCode CLI, as a development fallback.

    This is here because it is installed and it works, but it is **not a
    completion backend**.  OpenCode is an agent: it prepends its own
    system prompt, reads the project directory, and treats a question as
    a task to plan.  Given a question it answers with an offer to do
    work rather than with the answer.

    The agent replies are therefore detected and rejected, so a
    misconfigured deployment fails loudly instead of answering a student
    with "Ready. What would you like me to do?".  Use
    :class:`~campus_pu.llm.http_providers.GeminiProvider` for real
    answering.
    """

    name = "opencode"

    #: Replies that mean the agent treated the prompt as a task.
    AGENT_MARKERS = (
        "ready. what would you like",
        "what would you like me to",
        "what do you need help with",
        "let me know if you need",
        "how can i help",
        "i'm ready to help",
        "i am ready to help",
    )

    def __init__(self, model: str = "") -> None:
        super().__init__(model)

    def available(self) -> bool:
        return bool(opencode_executable())

    @classmethod
    def _looks_like_agent_reply(cls, text: str) -> bool:
        lowered = (text or "").strip().lower()
        if not lowered:
            return False
        return any(marker in lowered for marker in cls.AGENT_MARKERS)

    def generate(
        self,
        prompt: str,
        *,
        system: str = "",
        temperature: float = 0.1,
        max_tokens: int = 400,
    ) -> LLMResult:
        import time

        started = time.perf_counter()
        executable = opencode_executable()
        if not executable:
            return LLMResult(
                ok=False,
                provider=self.name,
                model=self.model,
                error="The OpenCode CLI is not installed.",
                elapsed_ms=(time.perf_counter() - started) * 1000,
            )

        full_prompt = f"{system}\n\n{prompt}".strip() if system else prompt
        command = [executable, "run", "--format", "json"]
        if self.model:
            command += ["--model", self.model]
        command.append(full_prompt)

        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                # The answer may hold Bangla, and the console's own
                # encoding is not UTF-8 on Windows.  A reader thread that
                # cannot decode the bytes dies, and the child then writes
                # into a pipe nobody is reading.
                encoding="utf-8",
                errors="replace",
                timeout=300,
                env=provider_env(),
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except subprocess.TimeoutExpired:
            return LLMResult(
                ok=False,
                provider=self.name,
                model=self.model,
                error="OpenCode did not finish within 300 seconds.",
                elapsed_ms=(time.perf_counter() - started) * 1000,
            )
        except Exception as error:  # pragma: no cover - defensive
            return LLMResult(
                ok=False,
                provider=self.name,
                model=self.model,
                error=f"{type(error).__name__}: {error}",
                elapsed_ms=(time.perf_counter() - started) * 1000,
            )

        text, errors = self._parse_events(completed.stdout or "")
        if errors:
            return LLMResult(
                text=text,
                ok=False,
                provider=self.name,
                model=self.model,
                error="; ".join(errors)[:400],
                elapsed_ms=(time.perf_counter() - started) * 1000,
            )
        if not text and completed.returncode != 0:
            stderr = (completed.stderr or "").strip().splitlines()
            tail = stderr[-1] if stderr else f"exit code {completed.returncode}"
            return LLMResult(
                ok=False,
                provider=self.name,
                model=self.model,
                error=tail[:400],
                elapsed_ms=(time.perf_counter() - started) * 1000,
            )
        if self._looks_like_agent_reply(text):
            return LLMResult(
                text=text,
                ok=False,
                provider=self.name,
                model=self.model,
                error=(
                    "OpenCode replied as an agent rather than answering the "
                    "question. It is not a completion backend; use Gemini or "
                    "a plain chat-completion API."
                ),
                elapsed_ms=(time.perf_counter() - started) * 1000,
            )
        return LLMResult(
            text=text,
            ok=True,
            provider=self.name,
            model=self.model,
            elapsed_ms=(time.perf_counter() - started) * 1000,
        )

    @staticmethod
    def _parse_events(raw: str) -> tuple[str, list[str]]:
        texts: list[str] = []
        errors: list[str] = []
        for line in raw.splitlines():
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(event, dict):
                continue
            part = event.get("part") or {}
            kind = event.get("type")
            if kind == "text":
                value = part.get("text")
                if isinstance(value, str) and value.strip():
                    texts.append(value.strip())
            elif kind == "error":
                # The error payload appears either at the top level of the
                # event or inside the part, depending on the CLI version.
                error = event.get("error") or part.get("error") or {}
                if isinstance(error, str):
                    errors.append(error)
                    continue
                data = error.get("data") or {}
                errors.append(
                    str(
                        data.get("message")
                        or error.get("name")
                        or error.get("message")
                        or "unknown error"
                    )
                )
        return "\n".join(texts), errors


# ----------------------------------------------------------------------
# Extractive fallback
# ----------------------------------------------------------------------

#: Words that turn a sentence into a question.
_QUESTION_WORDS = frozenset(
    """
    what which who whom whose when where why how
    list mention name tell give explain describe
    """.split()
)


def _is_question_echo(sentence: str, query_tokens: set[str]) -> bool:
    """Whether a sentence merely restates the question.

    A passage often contains the question it answers -- a FAQ heading, or
    the "question" line of a correction a student supplied.  Such a
    sentence matches the question perfectly and would win every
    similarity comparison, and quoting it back at the student is not an
    answer.  It has to look like a question *and* add nothing the
    question did not already say, so that a sentence like "Our vision"
    is still allowed to answer "what is the vision".

    A sentence that asks the question is an echo even when it wears a
    label.  The title of a correction is "Correction: What is the CSE
    laboratory registration code?", and the label is not information --
    it is the name of the document the answer sits in.  So a sentence
    that ends in a question mark is judged on how much of the question
    it repeats, rather than on whether it repeats it word for word.
    """

    stripped = (sentence or "").strip()
    if not stripped:
        return False
    content = set(content_tokens(stripped))
    if not content:
        return False
    lowered = stripped.lower()

    if stripped.endswith("?"):
        if content <= query_tokens:
            return True
        shared = content & query_tokens
        return len(shared) >= 2 and len(shared) >= 0.75 * len(query_tokens)

    if not content <= query_tokens:
        return False
    words = set(tokenize(lowered, drop_stopwords=True))
    return bool(words & _QUESTION_WORDS)


class ExtractiveProvider(LLMProvider):
    """A deterministic answerer that quotes the corpus and nothing else.

    This is not a language model.  It selects the sentences from the
    supplied passages that match the question and stitches them into an
    answer.  It cannot invent a fact, cannot invent a citation, and cannot
    be wrong in the way a model can be wrong -- which makes it the right
    fallback when no model is available, and the right oracle in the test
    suite.

    It also refuses.  When the best-matching sentence in the passages
    shares too little with the question, quoting the closest sentence
    would be answering a different question, so the provider says it
    cannot answer instead.  A fallback that never refuses is worse than
    useless: it hides the difference between "the corpus does not cover
    this" and "the model was bad".
    """

    name = "extractive"

    #: Minimum share of the question's content words that the quoted
    #: sentence must contain before it is treated as an answer.
    min_overlap = 0.34

    def __init__(self, model: str = "extractive-v1") -> None:
        super().__init__(model)

    def generate(
        self,
        prompt: str,
        *,
        system: str = "",
        temperature: float = 0.1,
        max_tokens: int = 400,
    ) -> LLMResult:
        import time

        started = time.perf_counter()
        sources = extract_sources_block(prompt)
        question = extract_question(prompt)

        query_tokens = set(content_tokens(question))
        if not query_tokens:
            return LLMResult(
                text="I could not find that in the Presidency University documents I have.",
                ok=True,
                provider=self.name,
                model=self.model,
                elapsed_ms=(time.perf_counter() - started) * 1000,
            )

        # How many passages mention each question term.  A term that
        # appears in only a few passages is the *specific* part of the
        # question; a term that appears in most of them is the topic.
        # Quoting a passage that shares only the topic answers a
        # different question, so the quoted sentence has to contain a
        # specific term.
        document_frequency: dict[str, int] = {}
        for _, body in sources:
            for token in set(tokenize(body)):
                document_frequency[token] = document_frequency.get(token, 0) + 1

        # A question's framing words ("list", "mention", "lead") are
        # absent from the passages almost by definition, so their absence
        # says nothing.  What matters is the *specific* term: the one the
        # question is really about.  A term that appears in at most one
        # passage is that term, and the quoted sentence has to contain
        # it.  "What is the Wi-Fi password?" has "password" in it, and
        # if no passage says "password", there is nothing to quote.
        #
        # A term that appears in *no* passage is not a specific term, it is
        # a missing one.  Counting it as specific made the rule
        # impossible to satisfy -- the quoted sentence was required to
        # contain a term that no passage contained -- and the answer was
        # refused.  It happened for real: "What is the emergency contact
        # number of the medical centre?" asks for "centre" and "number",
        # neither of which is in the passages, and both of which were
        # treated as the specific terms to look for.
        specificity_cutoff = 1
        present = {
            token for token in query_tokens if document_frequency.get(token, 0) > 0
        }
        specific = {
            token
            for token in present
            if document_frequency[token] <= specificity_cutoff
        }
        if not specific and present:
            # Every term the question is about appears in several
            # passages, so none of them is rare.  Asking for a rare term
            # anyway would ask for one that does not exist; asking for
            # the rarest term the passages *do* contain keeps the rule
            # meaningful and makes it satisfiable.
            rarest = min(document_frequency[token] for token in present)
            specific = {
                token for token in present if document_frequency[token] == rarest
            }
        rare_terms = specific

        picked: list[str] = []
        labels: list[str] = []
        best_overlap = 0.0

        for label, body in sources:
            # A passage of the student's own material is quoted
            # **whole** -- every sentence of it, in order -- rather
            # than the one sentence that shares the most words with
            # the question.
            #
            # A taught document laid out by day is one passage per
            # day, and the day's work is several sentences: picking
            # the single best-matching sentence quoted the day's
            # heading and nothing under it, because the heading
            # shares the most words with "what is on Day 2?" and the
            # work itself shares almost none.  The student was shown
            # a heading as though it were an answer.
            #
            # Only a **marked** passage gets this: a taught document,
            # marked by the answerer, or the student's own record
            # passage that **holds** something.  A P passage that
            # only says what the record does not hold -- "your SIMS
            # has no attendance page" -- is not an answer to anything,
            # and quoting it whole, which is what labelling every P
            # passage quotable did, answered "what have I missed?"
            # with the note about the missing page.  It keeps the
            # sentence-picking below, which is what it had before.
            is_own = _is_a_supplied_block(body) or (
                label[:1] == "P" and not _is_a_gap(body)
            )
            if is_own:
                block = " ".join(sentence.strip() for sentence in sentences(body) if sentence.strip())
                if block:
                    overlap = (
                        len(query_tokens & set(tokenize(block))) / len(query_tokens)
                        if query_tokens
                        else 0.0
                    )
                    best_overlap = max(best_overlap, overlap)
                    # A marked passage was put in front of the
                    # assistant because it answers this question, so
                    # it is quoted when it carries the question's
                    # words at all, and not only when it clears the
                    # bar set for a university page.  A day's block
                    # shares almost no words with "what do I need to
                    # study tomorrow?" -- it says "13 Dec" and the
                    # work -- and holding it to that bar is what left
                    # the student with a heading.
                    #
                    # A P passage keeps the bar: the record holds
                    # many passages, and most of them are not the
                    # answer to this question.
                    if overlap >= self.min_overlap or _is_a_supplied_block(body):
                        picked.append(block)
                        labels.append(label)
                        if len(picked) >= 4:
                            break
                        continue
            best_sentence = ""
            best_in_source = 0.0
            echo_sentence = ""
            echo_overlap = 0.0
            for sentence in sentences(body):
                tokens = set(tokenize(sentence))
                if not tokens:
                    continue
                overlap = len(query_tokens & tokens) / len(query_tokens)
                if rare_terms and not (rare_terms & tokens):
                    continue
                if _is_question_echo(sentence, query_tokens):
                    # The passage restates the question -- a FAQ heading,
                    # or the question a correction answers.  Quoting it
                    # back is never an answer, so it is kept only in case
                    # the passage offers nothing else.
                    if overlap > echo_overlap:
                        echo_overlap = overlap
                        echo_sentence = sentence.strip()
                    continue
                if overlap > best_in_source:
                    best_in_source = overlap
                    best_sentence = sentence.strip()
            if not best_sentence and echo_sentence:
                best_sentence = echo_sentence
                best_in_source = echo_overlap
            best_overlap = max(best_overlap, best_in_source)
            if best_sentence and best_in_source >= self.min_overlap:
                picked.append(best_sentence)
                labels.append(label)
            if len(picked) >= 4:
                break

        if not picked:
            text = "I could not find that in the Presidency University documents I have."
        else:
            text = " ".join(
                f"{sentence} [{label}]" for sentence, label in zip(picked, labels)
            )

        return LLMResult(
            text=text,
            ok=True,
            provider=self.name,
            model=self.model,
            elapsed_ms=(time.perf_counter() - started) * 1000,
            meta={"best_overlap": round(best_overlap, 4)},
        )


# ----------------------------------------------------------------------
# Prompt block helpers
# ----------------------------------------------------------------------

#: The mark that says a passage is the student's own material rather
#: than the university's words.  The answerer writes it as the first
#: line of every passage taken from a document the student handed it:
#: "Your document: <title>".  It is the one mark that is written by
#: the assistant rather than by the document, so it cannot be
#: confused with a title an official page happens to carry -- which
#: is what guessing from the opening words did, and why a taught
#: timetable was quoted as one sentence at a time.
_SUPPLIED_MARKER = "your document:"


def _is_a_supplied_block(body: str) -> bool:
    """Is this passage the student's own material, quoted whole?

    The answerer marks it, on the first line, so the reader of the
    prompt does not have to guess: an official passage carries the
    university page's own title, and a taught one carries the
    assistant's mark.  The distinction matters because the two kinds
    are quoted differently: the student's own passage is the thing
    they asked about, so it is quoted whole; an official page is
    evidence for the question, so the sentence that answers it is
    quoted.
    """

    lowered = (body or "").lstrip().lower()
    return lowered.startswith(_SUPPLIED_MARKER)


#: The words of a passage that says what the record does **not** hold.
#: They are the same words the answerer's own gap check uses, kept here
#: because the fallback answerer has to tell a record passage that
#: holds an answer from one that only reports a missing page.
_GAP_MARKERS = (
    "could not be read",
    "is not connected",
    "no attendance page",
    "nothing was found there",
    "could not be read from it",
    "no message has arrived",
    "no group message has arrived",
)


def _is_a_gap(body: str) -> bool:
    """Does this passage only say what the record does not hold?"""

    text = (body or "").lower()
    if not text.strip():
        return False
    return any(marker in text for marker in _GAP_MARKERS)


def extract_sources_block(prompt: str) -> list[tuple[str, str]]:
    """Pull the ``[S1] ...`` source blocks out of a prompt.

    Parsing stops at the ``END SOURCES`` delimiter.  Without it the
    question and the instructions get swallowed into the last source, and
    the answerer quotes the prompt back at the student.

    The last source used to be parsed twice: the block was appended when
    the delimiter was reached *and* again after the loop, because the
    label and the buffer were still set.  The extractive provider could
    then quote the same passage twice in one answer.  It did not show up
    in the 160-question baseline, but it was a real defect in the
    fallback answerer and it now has a test.
    """

    sources: list[tuple[str, str]] = []
    current_label: str | None = None
    buffer: list[str] = []

    for line in prompt.splitlines():
        stripped = line.strip()

        if stripped.upper().startswith("END SOURCES"):
            break

        # "[S1]" is a corpus passage; "[P1]" is the student's own record.
        # Both are sources, and both have to be parsed out of the prompt,
        # or the personal evidence is silently dropped and the fallback
        # answerer quotes only the corpus.
        #
        # "[E1]" is a page of the open web, and it has to be parsed too --
        # and as its **own** source.  It was not recognised here, so an
        # external page was glued onto the body of the corpus passage
        # before it, and the fallback answerer quoted a whole web page
        # as though it were the university's own passage: the student
        # was shown navigation links and a sign-in form under a corpus
        # citation.  A label is one letter and a number, whatever letter
        # the answerer put there.
        if (
            len(stripped) >= 3
            and stripped[0] == "["
            and stripped[1].isalpha()
            and stripped[2].isdigit()
            and "]" in stripped
        ):
            if current_label and buffer:
                sources.append((current_label, "\n".join(buffer).strip()))
            # The label is the part between the brackets, without them.
            # Keeping the opening bracket would make the provider emit
            # "[[S1]" and the citation would not match.
            label = stripped[1:].partition("]")[0].strip()
            current_label = label
            buffer = []
        elif current_label is not None:
            buffer.append(line)

    if current_label and buffer:
        sources.append((current_label, "\n".join(buffer).strip()))
    return sources


def extract_question(prompt: str) -> str:
    """Pull the question back out of a prompt.

    The question sits between ``QUESTION:`` and ``END QUESTION``.  The
    instructions after it are not part of the question, and including them
    pollutes the query terms the extractive provider matches on.
    """

    marker = "QUESTION:"
    if marker not in prompt:
        return prompt.strip()

    body = prompt.split(marker, 1)[1]
    end = body.upper().find("END QUESTION")
    if end != -1:
        body = body[:end]
    return body.strip()


# ----------------------------------------------------------------------
# Factory
# ----------------------------------------------------------------------

def build_provider(settings: Settings) -> LLMProvider:
    """Choose a provider, honouring ``settings.llm_provider``.

    ``gemini`` asks for Google and nothing else.  ``extractive`` (and
    its older name ``offline``) asks for the deterministic fallback.
    ``auto`` -- the default -- asks for Gemini when a key is configured
    and falls back to the deterministic answerer when there is none, so
    a machine with no key still answers from the corpus instead of
    failing outright.
    """

    choice = (settings.llm_provider or "auto").lower()

    if choice == "offline":
        return ExtractiveProvider()
    if choice == "extractive":
        return ExtractiveProvider()
    if choice == "gemini":
        from .http_providers import GeminiProvider, gemini_keys

        keys = gemini_keys()
        return GeminiProvider(
            model=settings.llm_model,
            api_key=keys[0] if keys else "",
        )

    # auto: the one real backend when it is configured, and the
    # deterministic fallback when it is not.
    #
    # The OpenCode CLI is deliberately NOT in this chain, and this
    # function never returns it.  It is an agent, not a completion
    # endpoint: it prepends its own system prompt and answers "Ready.
    # What would you like me to do?" instead of the question.  It stays
    # in the module for development, and the guard in OpenCodeProvider
    # rejects its agent replies rather than passing them on as answers.
    from .http_providers import GeminiProvider, gemini_keys

    keys = gemini_keys()
    if keys:
        return GeminiProvider(
            model=settings.llm_model,
            api_key=keys[0],
        )

    return ExtractiveProvider()
