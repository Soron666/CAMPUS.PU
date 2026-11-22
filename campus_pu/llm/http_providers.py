"""Direct HTTP completion providers.

The OpenCode CLI turned out to be a poor completion backend for a
grounded question-answering system: it is an *agent*, so it prepends its
own system prompt, offers to do work, and treats a question as a task to
plan.  A chat-completion API has no such framing, so this module talks
directly to one.

Two are implemented:

    ollama   the intended local path.  A quantised open-weights model
             served by Ollama on the student's own machine.  No network,
             no account, no cost.
    gemini   Google's REST API.  Used here only because this machine has
             no Ollama installed; it is a stand-in for the local model,
             not part of the intended deployment.

Both return the same shape, and both are plain completions: the prompt
reaches the model as written, with nothing inserted in front of it.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Any

from .provider import LLMProvider, LLMResult

GEMINI_ENDPOINT = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)


class GeminiProvider(LLMProvider):
    """Google's Gemini REST API, called directly."""

    name = "gemini"

    def __init__(self, model: str = "gemini-2.5-flash", api_key: str = "") -> None:
        super().__init__(model)
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY", "")
        self.timeout = 120.0

    def available(self) -> bool:
        return bool(self.api_key)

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

        body: dict[str, Any] = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": max_tokens,
            },
        }
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}

        url = GEMINI_ENDPOINT.format(model=self.model)
        request = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": self.api_key,
            },
        )

        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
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
        except (urllib.error.URLError, OSError, ValueError) as error:
            return LLMResult(
                ok=False,
                provider=self.name,
                model=self.model,
                error=f"{type(error).__name__}: {error}",
                elapsed_ms=(time.perf_counter() - started) * 1000,
            )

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
                model=self.model,
                error=f"No text in the response: {reason}",
                elapsed_ms=(time.perf_counter() - started) * 1000,
            )

        usage = payload.get("usageMetadata", {}) or {}
        return LLMResult(
            text="\n".join(parts),
            ok=True,
            provider=self.name,
            model=self.model,
            elapsed_ms=(time.perf_counter() - started) * 1000,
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
