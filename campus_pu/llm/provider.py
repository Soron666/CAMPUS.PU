"""Language-model providers.

CAMPUS.PU is designed to run a local model through Ollama.  Two other
providers exist so the system still works on a machine where that is not
possible, and so the test suite never needs a model at all:

    ollama    the intended path.  A quantised open-weights model served
              locally.  No network, no account.
    opencode  the OpenCode CLI, used as a development fallback.  It can
              talk to a local model too, but it may also reach a hosted
              provider, so it is never the default.
    extractive a deterministic, offline answerer that quotes the retrieved
              passages.  It cannot hallucinate, because it only ever
              copies corpus text.  It exists so that the grounding
              pipeline can be exercised and tested without a model.

The provider is deliberately a narrow interface: one method, text in and
text out.  Everything model-specific lives behind it.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import urllib.error
import urllib.request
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
# Ollama
# ----------------------------------------------------------------------

class OllamaProvider(LLMProvider):
    """A local Ollama server.

    The request is retried a few times.  A local server on a laptop can
    refuse a connection while it is busy loading a model or recovering
    from one, and a benchmark run that dies because of a transient
    refusal of connection loses the measurement -- which is exactly what
    happened once during development.
    """

    name = "ollama"

    def __init__(
        self,
        model: str = "qwen2.5:3b-instruct-q4_K_M",
        host: str = "http://127.0.0.1:11434",
        *,
        retries: int = 3,
        retry_delay: float = 4.0,
        keep_alive: str = "10m",
    ) -> None:
        super().__init__(model)
        self.host = host.rstrip("/")
        self.retries = max(1, retries)
        self.retry_delay = retry_delay
        #: How long Ollama keeps the model in memory after the request.
        #: Without this, Ollama unloads the model a few minutes after the
        #: last question and the *next* question pays for loading it
        #: again -- on a laptop that is several seconds before the first
        #: token, every single time.  Measured here: with the model held
        #: in memory a question's wall clock fell from about 14.5 s to
        #: about 8.5 s, because the loading time was simply gone.
        self.keep_alive = keep_alive

    def _payload(self, messages: list[dict[str, str]], *, stream: bool,
                 temperature: float, max_tokens: int) -> bytes:
        """The request body for one call.

        ``keep_alive`` is the single biggest speed lever available
        locally, and it costs nothing: it asks the server to keep the
        model resident instead of unloading it after every question.
        """

        body: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": stream,
            "options": {"temperature": temperature, "num_predict": max_tokens},
        }
        if self.keep_alive:
            body["keep_alive"] = self.keep_alive
        return json.dumps(body).encode("utf-8")

    def available(self) -> bool:
        try:
            with urllib.request.urlopen(f"{self.host}/api/tags", timeout=2.0):
                return True
        except (urllib.error.URLError, OSError, ValueError):
            return False

    def list_models(self) -> list[str]:
        try:
            with urllib.request.urlopen(f"{self.host}/api/tags", timeout=5.0) as response:
                body = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, OSError, ValueError, json.JSONDecodeError):
            return []
        return [entry.get("name", "") for entry in body.get("models", [])]

    def generate_stream(
        self,
        prompt: str,
        *,
        system: str = "",
        temperature: float = 0.1,
        max_tokens: int = 400,
    ) -> Iterator[str]:
        """Stream the answer from the Ollama server.

        Ollama's chat endpoint can return newline-delimited JSON, one
        object per token, when ``stream`` is true.  Reading it line by
        line is what makes the answer appear as it is written rather
        than all at once at the end, which is the single biggest thing
        that makes an interface feel like a conversation.

        The retries are the same as :meth:`generate`.  A local server
        refuses connections while it is loading a model, and a chat
        interface that gives up on the first refusal looks broken.
        """

        import time

        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        payload = self._payload(
            messages,
            stream=True,
            temperature=temperature,
            max_tokens=max_tokens,
        )

        last_error = ""
        for attempt in range(self.retries):
            request = urllib.request.Request(
                f"{self.host}/api/chat",
                data=payload,
                headers={"Content-Type": "application/json"},
            )
            try:
                with urllib.request.urlopen(request, timeout=300) as response:
                    for raw in response:
                        line = raw.decode("utf-8", "replace").strip()
                        if not line:
                            continue
                        try:
                            event = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        if not isinstance(event, dict):
                            continue
                        if event.get("error"):
                            raise ProviderError(str(event["error"]))
                        message = event.get("message") or {}
                        chunk = message.get("content") or ""
                        if chunk:
                            yield chunk
                        if event.get("done"):
                            return
                    return
            except urllib.error.HTTPError as error:
                # A 4xx is the model's answer, not a transport problem:
                # retrying it will not help.
                detail = ""
                try:
                    detail = error.read().decode("utf-8", "replace")[:300]
                except Exception:
                    pass
                raise ProviderError(f"HTTP {error.code}: {detail}")
            except (urllib.error.URLError, OSError, ValueError) as error:
                last_error = f"{type(error).__name__}: {error}"
                if attempt + 1 < self.retries:
                    time.sleep(self.retry_delay * (attempt + 1))
                    continue
                raise ProviderError(last_error)

        raise ProviderError(last_error or "the model backend failed")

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
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        payload = self._payload(
            messages,
            stream=False,
            temperature=temperature,
            max_tokens=max_tokens,
        )

        last_error = ""
        for attempt in range(self.retries):
            request = urllib.request.Request(
                f"{self.host}/api/chat",
                data=payload,
                headers={"Content-Type": "application/json"},
            )
            try:
                with urllib.request.urlopen(request, timeout=300) as response:
                    body = json.loads(response.read().decode("utf-8"))
            except urllib.error.HTTPError as error:
                # A 4xx is the model's answer, not a transport problem:
                # retrying it will not help.
                detail = ""
                try:
                    detail = error.read().decode("utf-8", "replace")[:300]
                except Exception:
                    pass
                return LLMResult(
                    ok=False,
                    provider=self.name,
                    model=self.model,
                    error=f"HTTP {error.code}: {detail}",
                    elapsed_ms=(time.perf_counter() - started) * 1000,
                )
            except (urllib.error.URLError, OSError, ValueError, json.JSONDecodeError) as error:
                last_error = f"{type(error).__name__}: {error}"
                if attempt + 1 < self.retries:
                    time.sleep(self.retry_delay * (attempt + 1))
                    continue
                return LLMResult(
                    ok=False,
                    provider=self.name,
                    model=self.model,
                    error=last_error,
                    elapsed_ms=(time.perf_counter() - started) * 1000,
                )

            message = body.get("message", {}) or {}
            return LLMResult(
                text=(message.get("content") or "").strip(),
                ok=True,
                provider=self.name,
                model=self.model,
                elapsed_ms=(time.perf_counter() - started) * 1000,
                meta={
                    "eval_count": body.get("eval_count"),
                    "total_duration": body.get("total_duration"),
                },
            )

        return LLMResult(
            ok=False,
            provider=self.name,
            model=self.model,
            error=last_error,
            elapsed_ms=(time.perf_counter() - started) * 1000,
        )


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
    :class:`OllamaProvider` or :class:`~campus_pu.llm.http_providers.GeminiProvider`
    for real answering.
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
                    "question. It is not a completion backend; use Ollama or "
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
    """

    stripped = (sentence or "").strip()
    if not stripped:
        return False
    content = set(content_tokens(stripped))
    if not content or not content <= query_tokens:
        return False
    lowered = stripped.lower()
    if stripped.endswith("?"):
        return True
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
        if stripped.startswith(("[S", "[P")) and "]" in stripped:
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
    """Choose a provider, honouring ``settings.llm_provider``."""

    choice = (settings.llm_provider or "auto").lower()

    if choice == "offline":
        return ExtractiveProvider()
    if choice == "extractive":
        return ExtractiveProvider()
    if choice == "ollama":
        return OllamaProvider(
            model=settings.llm_model or "qwen2.5:3b-instruct-q4_K_M",
            host=settings.ollama_host,
            keep_alive=settings.ollama_keep_alive,
        )
    if choice == "gemini":
        from .http_providers import GeminiProvider, gemini_keys

        keys = gemini_keys()
        return GeminiProvider(
            model=settings.llm_model or "gemini-2.5-flash",
            api_key=keys[0] if keys else "",
        )
    if choice == "opencode":
        return OpenCodeProvider(model=settings.llm_model)

    # auto: a local model first, then a plain completion API, then the
    # deterministic fallback.
    #
    # The OpenCode CLI is deliberately NOT in this chain.  It is an
    # agent, not a completion endpoint: it prepends its own system
    # prompt and answers "Ready. What would you like me to do?" instead
    # of the question.  It stays available behind an explicit
    # `--llm opencode` for development, and the guard in
    # OpenCodeProvider rejects its agent replies rather than passing
    # them on as answers.
    ollama = OllamaProvider(
        model=settings.llm_model or "qwen2.5:3b-instruct-q4_K_M",
        host=settings.ollama_host,
        keep_alive=settings.ollama_keep_alive,
    )
    if ollama.available():
        return ollama

    from .http_providers import GeminiProvider, gemini_keys

    keys = gemini_keys()
    if keys:
        return GeminiProvider(
            model=settings.llm_model or "gemini-2.5-flash",
            api_key=keys[0],
        )

    return ExtractiveProvider()
