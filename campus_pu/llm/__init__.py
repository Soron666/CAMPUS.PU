"""CAMPUS.PU language-model layer: providers and prompts."""

from .prompts import (
    REFUSAL_TEXT,
    SYSTEM_PROMPT,
    build_grounded_prompt,
    build_no_evidence_prompt,
)
from .provider import (
    ExtractiveProvider,
    LLMProvider,
    LLMResult,
    OllamaProvider,
    OpenCodeProvider,
    build_provider,
)

__all__ = [
    "ExtractiveProvider",
    "LLMProvider",
    "LLMResult",
    "OllamaProvider",
    "OpenCodeProvider",
    "REFUSAL_TEXT",
    "SYSTEM_PROMPT",
    "build_grounded_prompt",
    "build_no_evidence_prompt",
    "build_provider",
]
