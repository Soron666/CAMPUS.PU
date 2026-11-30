"""Direct HTTP completion providers.

The OpenCode CLI turned out to be a poor completion backend for a
grounded question-answering system: it is an *agent*, so it prepends its
own system prompt, offers to do work, and treats a question as a task to
plan.  A chat-completion API has no such framing, so this module talks
directly to one.

One is implemented:

    gemini   Google's Gemini API, with an API key from Google AI Studio.
             This is the real backend: the question and the retrieved
             passages are sent to Google, so it is opt-in in the sense
             that it needs GEMINI_API_KEY.  Without a key the system
             falls back to the deterministic extractive answerer, which
             quotes the corpus and cannot invent anything.

It returns a plain completion: the prompt reaches the model as written,
with nothing inserted in front of it.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Any, Iterator

from .provider import LLMProvider, LLMResult, ProviderError

GEMINI_ENDPOINT = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)
GEMINI_STREAM_ENDPOINT = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}"
    ":streamGenerateContent?alt=sse"
)

DEFAULT_GEMINI_MODEL = "gemini-flash-lite-latest"

# Google retires a model for some keys and not for others, and it caps
# the free tier differently from the paid one.  A key that is refused a
# model gets a 404 ("no longer available"), a key that has no capacity
# for it gets a 503 ("high demand"), and a key that has spent its
# allowance gets a 429.  None of those is the student's mistake, and
# none of them should cost them the answer: the next model on this list
# is tried instead.
#
# The list starts with the models a free or brand-new key can actually
# use, and ends with the ones only a paying key reaches, so the first
# name that answers is the one that keeps answering.
GEMINI_MODEL_FALLBACKS = (
    "gemini-flash-lite-latest",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-flash-latest",
    "gemini-2.5-flash",
)


def _clean_model_name(name: str) -> str:
    """The model name the API expects, or '' if this is not one.

    Google names a model ``models/gemini-...`` in its own messages, and
    a student who copies that name out of an error message would
    otherwise have ``models/models/gemini-...`` sent to the API.
    """

    text = (name or "").strip()
    if text.lower().startswith("models/"):
        text = text[len("models/") :]
    if not text.lower().startswith(("gemini-", "gemma-")):
        return ""
    return text


def resolve_gemini_model(configured: str = "") -> str:
    """The Gemini model to call.

    ``CAMPUS_PU_LLM_MODEL`` may hold a name that is not a Gemini model
    name, and that is not a Gemini model name: sent to Google it comes
    back as a 404 and every answer fails.  A name that is not a Gemini
    one is therefore ignored, and ``CAMPUS_PU_GEMINI_MODEL`` (or the
    default) is used instead.
    """

    explicit = os.environ.get("CAMPUS_PU_GEMINI_MODEL", "").strip()
    if explicit:
        return _clean_model_name(explicit) or DEFAULT_GEMINI_MODEL
    name = _clean_model_name(configured)
    if name:
        return name
    return DEFAULT_GEMINI_MODEL


def _model_refused(error: str) -> bool:
    """Is this failure about the model rather than about the question?

    A retired model, a model with no capacity and a spent allowance all
    say "this model, not this request".  A bad request, a refused
    prompt and a network error do not, and must not be retried blindly
    against other models.
    """

    text = (error or "").lower()
    if "http 404" in text or "http 429" in text or "http 503" in text:
        return True
    return "no longer available" in text or "high demand" in text


def _model_thinks(model: str) -> bool:
    """Does this model think before it answers?

    The 2.5 family does, and the thinking is counted against the token
    budget, so it is switched off for those.  The flash-lite family
    refuses the field outright -- it answers "invalid argument" -- so it
    is never sent there.
    """

    name = (model or "").lower()
    return "2.5-flash" in name or "2.5-pro" in name


def _thinking_refused(code: int, detail: str) -> bool:
    """Did the model refuse the request because of the thinking field?

    The refusal does not always name the field: the flash-lite models
    answer a request carrying ``thinkingConfig`` with a plain "invalid
    argument".  So any 400 is treated as a reason to send the request
    again without the field -- one extra request, and the error is
    reported unchanged if it was about something else.
    """

    return code == 400


def _retired_by_google(detail: str) -> bool:
    """Has Google retired this model for this key?

    "No longer available to new users" is the answer, and it is an
    answer about the key as well as the model: another key may still be
    allowed to use it.  The model is remembered as refused so that the
    next question does not pay for the attempt again.
    """

    return "no longer available" in (detail or "").lower()


def _chain_failure(error: str, tried: int) -> str:
    """The failure to report when every model that was tried was refused."""

    text = (error or "Gemini returned no text.").strip()
    if tried > 1:
        return f"{text} (every model that was tried was refused)"
    return text


def _error_detail(error: urllib.error.HTTPError) -> str:
    """What Google said, in its own words."""

    try:
        raw = error.read().decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        raw = ""
    finally:
        # The error carries a file handle; nothing reads it again.
        try:
            error.close()
        except Exception:  # noqa: BLE001
            pass
    try:
        payload = json.loads(raw)
        message = payload.get("error", {}).get("message", "")
        if isinstance(message, str) and message:
            return message
    except ValueError:
        pass
    return raw[:300]


class GeminiProvider(LLMProvider):
    """Google's Gemini REST API, called directly."""

    name = "gemini"

    def __init__(self, model: str = DEFAULT_GEMINI_MODEL, api_key: str = "") -> None:
        super().__init__(resolve_gemini_model(model))
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY", "")
        self.timeout = 120.0
        # Whether the model understands ``thinkingConfig``.  None means it
        # has not been asked yet, so the field is sent and the answer
        # decides.
        self._thinking_ok: bool | None = None
        #: The models this key is not allowed to use any more.  Google
        #: retires a model for some keys and not for others, and a
        #: retired model is not worth asking again.
        self._retired: set[str] = set()

    def available(self) -> bool:
        return bool(self.api_key)

    def _body(
        self,
        prompt: str,
        system: str,
        temperature: float,
        max_tokens: int,
        thinking: bool = True,
    ) -> dict[str, Any]:
        generation: dict[str, Any] = {
            "temperature": temperature,
            "maxOutputTokens": max_tokens,
        }
        # Gemini's thinking models "think" before they answer, and the
        # thinking is counted against maxOutputTokens.  With the token cap
        # this project uses, the thinking can eat the whole budget and the
        # reply comes back with no text at all.  A grounded answer needs no
        # thinking, so it is switched off -- but only for the models that
        # know the field, which is why a model that refuses it is tried
        # again without it.
        if thinking:
            generation["thinkingConfig"] = {"thinkingBudget": 0}
        body: dict[str, Any] = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": generation,
        }
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        return body

    def _candidates(self) -> list[str]:
        """The models to try, in order.  The one that was asked for first."""

        ordered = [self.model]
        for name in GEMINI_MODEL_FALLBACKS:
            if name not in ordered:
                ordered.append(name)
        # A model this key has been told is retired is not asked again.
        return [name for name in ordered if name not in self._retired]

    def _request(self, model: str, body: dict[str, Any], stream: bool = False):
        url = (
            GEMINI_STREAM_ENDPOINT.format(model=model)
            if stream
            else GEMINI_ENDPOINT.format(model=model)
        )
        return urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": self.api_key,
            },
        )

    def _payload(
        self, model: str, prompt: str, system: str, temperature: float, max_tokens: int
    ) -> dict[str, Any]:
        """The request body for this model.

        The thinking field is only sent to the models that understand it:
        the flash-lite models answer a request carrying it with "invalid
        argument", and one refused request is one refused question.
        """

        thinking = self._thinking_ok is not False and _model_thinks(model)
        return self._body(
            prompt, system, temperature, max_tokens, thinking=thinking
        )

    def generate_stream(
        self,
        prompt: str,
        *,
        system: str = "",
        temperature: float = 0.1,
        max_tokens: int = 400,
    ) -> Iterator[str]:
        """Yield the answer as Gemini writes it (server-sent events).

        The models are tried in turn.  A key that may not use the first
        one -- because it was retired, or because this key's tier has no
        capacity for it -- still gets its answer from the next.
        """

        if not self.api_key:
            raise ProviderError("No Gemini API key was configured.")

        first = ""
        tried = 0
        for model in self._candidates():
            tried += 1
            produced = False
            try:
                for chunk in self._stream_once(
                    model, prompt, system, temperature, max_tokens
                ):
                    produced = True
                    yield chunk
            except ProviderError as error:
                if not first:
                    first = str(error)
                if not _model_refused(str(error)):
                    raise
                if _retired_by_google(str(error)):
                    self._retired.add(model)
                continue
            if produced:
                if model != self.model:
                    # Remember what worked: the next question does not pay
                    # for the failed attempt again.
                    self.model = model
                return
        raise ProviderError(_chain_failure(first, tried))

    def _stream_once(
        self,
        model: str,
        prompt: str,
        system: str,
        temperature: float,
        max_tokens: int,
    ) -> Iterator[str]:
        body = self._payload(model, prompt, system, temperature, max_tokens)
        try:
            response = urllib.request.urlopen(
                self._request(model, body, stream=True), timeout=self.timeout
            )
        except urllib.error.HTTPError as error:
            detail = _error_detail(error)
            if _retired_by_google(detail):
                # This key may not use this model at all.  Asking again
                # would only be told the same thing.
                self._retired.add(model)
            if _thinking_refused(error.code, detail):
                self._thinking_ok = False
                body = self._body(
                    prompt, system, temperature, max_tokens, thinking=False
                )
                try:
                    response = urllib.request.urlopen(
                        self._request(model, body, stream=True), timeout=self.timeout
                    )
                except urllib.error.HTTPError as retry_error:
                    raise ProviderError(
                        f"Gemini HTTP {retry_error.code}: {_error_detail(retry_error)}"
                    ) from retry_error
                except (urllib.error.URLError, OSError) as retry_error:
                    raise ProviderError(
                        f"Gemini could not be reached: {retry_error}"
                    ) from retry_error
            else:
                raise ProviderError(f"Gemini HTTP {error.code}: {detail}") from error
        except (urllib.error.URLError, OSError) as error:
            raise ProviderError(f"Gemini could not be reached: {error}") from error

        if self._thinking_ok is None:
            self._thinking_ok = True
        with response as stream:
            for raw in stream:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                try:
                    payload = json.loads(line[5:].strip())
                except ValueError:
                    continue
                for candidate in payload.get("candidates", []) or []:
                    content = candidate.get("content", {}) or {}
                    for part in content.get("parts", []) or []:
                        text = part.get("text")
                        if isinstance(text, str) and text:
                            yield text

    def generate(
        self,
        prompt: str,
        *,
        system: str = "",
        temperature: float = 0.1,
        max_tokens: int = 400,
    ) -> LLMResult:
        started = time.perf_counter()

        if not self.api_key:
            return LLMResult(
                ok=False,
                provider=self.name,
                model=self.model,
                error="No Gemini API key was configured.",
                elapsed_ms=(time.perf_counter() - started) * 1000,
            )

        first: LLMResult | None = None
        tried = 0
        for model in self._candidates():
            tried += 1
            last = self._generate_once(
                model, prompt, system, temperature, max_tokens
            )
            if last.ok:
                if model != self.model:
                    # Remember what worked: the next question does not pay
                    # for the failed attempt again.
                    self.model = model
                last.elapsed_ms = (time.perf_counter() - started) * 1000
                return last
            if first is None:
                first = last
            if not _model_refused(last.error or ""):
                break

        if first is None:  # pragma: no cover - the candidate list is never empty
            first = LLMResult(
                ok=False,
                provider=self.name,
                model=self.model,
                error="No Gemini model was tried.",
            )
        # The *first* failure is the one reported.  It came from the model
        # that was asked for; a later model being retired is not the
        # reason the question went unanswered, and saying so would send
        # the student looking in the wrong place.
        first.error = _chain_failure(first.error, tried)
        first.elapsed_ms = (time.perf_counter() - started) * 1000
        return first

    def _generate_once(
        self,
        model: str,
        prompt: str,
        system: str,
        temperature: float,
        max_tokens: int,
    ) -> LLMResult:
        body = self._payload(model, prompt, system, temperature, max_tokens)
        try:
            with urllib.request.urlopen(
                self._request(model, body), timeout=self.timeout
            ) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            detail = _error_detail(error)
            if _retired_by_google(detail):
                # This key may not use this model at all.  Asking again
                # would only be told the same thing.
                self._retired.add(model)
            if _thinking_refused(error.code, detail):
                self._thinking_ok = False
                body = self._body(
                    prompt, system, temperature, max_tokens, thinking=False
                )
                try:
                    with urllib.request.urlopen(
                        self._request(model, body), timeout=self.timeout
                    ) as response:
                        payload = json.loads(response.read().decode("utf-8"))
                except urllib.error.HTTPError as retry_error:
                    return LLMResult(
                        ok=False,
                        provider=self.name,
                        model=model,
                        error=f"HTTP {retry_error.code}: {_error_detail(retry_error)}",
                    )
                except (urllib.error.URLError, OSError, ValueError) as retry_error:
                    return LLMResult(
                        ok=False,
                        provider=self.name,
                        model=model,
                        error=f"{type(retry_error).__name__}: {retry_error}",
                    )
            else:
                return LLMResult(
                    ok=False,
                    provider=self.name,
                    model=model,
                    error=f"HTTP {error.code}: {detail}",
                )
        except (urllib.error.URLError, OSError, ValueError) as error:
            return LLMResult(
                ok=False,
                provider=self.name,
                model=model,
                error=f"{type(error).__name__}: {error}",
            )

        if self._thinking_ok is None:
            self._thinking_ok = True
        parts: list[str] = []
        for candidate in payload.get("candidates", []) or []:
            content = candidate.get("content", {}) or {}
            for part in content.get("parts", []) or []:
                text = part.get("text")
                if isinstance(text, str) and text.strip():
                    parts.append(text.strip())

        if not parts:
            feedback = payload.get("promptFeedback", {}) or {}
            reason = feedback.get("blockReason") or "the model returned no text"
            return LLMResult(
                ok=False,
                provider=self.name,
                model=model,
                error=f"No text in the response: {reason}",
            )

        usage = payload.get("usageMetadata", {}) or {}
        return LLMResult(
            text="\n".join(parts),
            ok=True,
            provider=self.name,
            model=model,
            meta={
                "prompt_tokens": usage.get("promptTokenCount"),
                "output_tokens": usage.get("candidatesTokenCount"),
            },
        )


def gemini_keys() -> list[str]:
    """Any Gemini keys present in the environment."""

    keys: list[str] = []
    for name in ("GEMINI_API_KEY", "GOOGLE_GENERATIVE_AI_API_KEY"):
        value = os.environ.get(name, "").strip()
        if value:
            keys.append(value)
    return keys

