"""Provider contracts shared by every adapter."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable


class ProviderError(Exception):
    def __init__(self, message: str, *, code: str = "provider_error", retryable: bool = False) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.retryable = retryable


class ProviderUnavailable(ProviderError):
    def __init__(self, message: str) -> None:
        super().__init__(message, code="provider_unavailable", retryable=False)


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: int = 0


@dataclass
class LLMResult:
    data: dict[str, Any]
    raw_text: str = ""
    provider: str = "unknown"
    model: str = ""
    usage: Usage = field(default_factory=Usage)
    degraded: bool = False
    fallback: bool = False


@runtime_checkable
class LLMProvider(Protocol):
    name: str

    def available(self) -> bool: ...

    def complete(
        self,
        *,
        system: str,
        user: str,
        json_schema: dict | None = None,
        temperature: float = 0.2,
        max_tokens: int = 2400,
    ) -> LLMResult: ...


@runtime_checkable
class EmbeddingProvider(Protocol):
    name: str
    dimensions: int

    def available(self) -> bool: ...

    def embed(self, texts: list[str]) -> list[list[float]]: ...


@runtime_checkable
class SpeechProvider(Protocol):
    name: str

    def available(self) -> bool: ...

    def synthesize(self, *, text: str, language: str, voice: str | None = None) -> tuple[bytes, str]: ...


@runtime_checkable
class TranscriptionProvider(Protocol):
    name: str

    def available(self) -> bool: ...

    def transcribe(self, *, audio: bytes, filename: str, language: str | None) -> str: ...


def estimate_cost(input_tokens: int, output_tokens: int, in_price: float, out_price: float) -> float:
    return round((input_tokens / 1000) * in_price + (output_tokens / 1000) * out_price, 6)


def approximate_tokens(text: str) -> int:
    """Cheap, deterministic token estimate (~4 chars per token)."""
    return max(1, len(text) // 4)
