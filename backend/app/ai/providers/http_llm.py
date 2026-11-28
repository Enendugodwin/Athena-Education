"""HTTP LLM adapters.

No key is ever read from the frontend; every adapter reads its credential from
the server-side settings object. A missing key means ``available() is False``
and the orchestrator moves to the next provider in the chain.
"""

from __future__ import annotations

import json
import time
from typing import Any

import httpx

from app.ai.base import LLMResult, ProviderError, Usage, approximate_tokens, estimate_cost
from app.core.config import settings


def _extract_json(text: str) -> dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("```", 2)[1]
        if text.startswith("json"):
            text = text[4:]
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1:
        raise ProviderError("Model did not return JSON", code="invalid_json", retryable=True)
    try:
        return json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise ProviderError(f"Malformed JSON: {exc}", code="invalid_json", retryable=True) from exc


class OpenAIChatProvider:
    """Works with OpenAI and any OpenAI-compatible endpoint (DeepSeek, Groq, Ollama, vLLM)."""

    def __init__(
        self,
        *,
        name: str,
        api_key: str | None,
        base_url: str,
        model: str,
        in_price: float = 0.00015,
        out_price: float = 0.0006,
        timeout: float | None = None,
        json_mode: bool = True,
        extra_headers: dict[str, str] | None = None,
        reasoning_effort: str | None = None,
    ) -> None:
        self.name = name
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.in_price = in_price
        self.out_price = out_price
        self.timeout = timeout or settings.ai_request_timeout
        self.json_mode = json_mode
        self.extra_headers = extra_headers or {}
        # Only send this where the endpoint accepts it; strict OpenAI-compatible
        # servers may reject unknown fields.
        self.reasoning_effort = reasoning_effort

    def available(self) -> bool:
        return bool(self.api_key) or "localhost" in self.base_url or "127.0.0.1" in self.base_url

    def complete(
        self,
        *,
        system: str,
        user: str,
        json_schema: dict | None = None,
        temperature: float = 0.2,
        max_tokens: int = 2400,
    ) -> LLMResult:
        if not self.available():
            raise ProviderError(f"{self.name} is not configured", code="unconfigured")

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if self.json_mode:
            payload["response_format"] = {"type": "json_object"}
        if self.reasoning_effort:
            payload["reasoning_effort"] = self.reasoning_effort

        headers = {"Content-Type": "application/json", **self.extra_headers}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        started = time.perf_counter()
        try:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.post(f"{self.base_url}/chat/completions", headers=headers, json=payload)
        except httpx.TimeoutException as exc:
            raise ProviderError(f"{self.name} timed out", code="timeout", retryable=True) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"{self.name} request failed: {exc}", code="network", retryable=True) from exc

        latency = int((time.perf_counter() - started) * 1000)
        if response.status_code >= 400:
            retryable = response.status_code >= 500 or response.status_code == 429
            raise ProviderError(
                f"{self.name} returned {response.status_code}: {response.text[:300]}",
                code="upstream_error",
                retryable=retryable,
            )

        body = response.json()
        try:
            choice = body["choices"][0]
            message = choice.get("message") or {}
            content = message.get("content") or ""
            finish_reason = choice.get("finish_reason")
        except (KeyError, IndexError) as exc:
            raise ProviderError(f"{self.name} returned an unexpected body", code="bad_response") from exc

        # Reasoning models can spend the whole budget on hidden deliberation and
        # return truncated or empty content. Both are retryable with a bigger
        # budget, and both must be reported precisely rather than as "bad JSON".
        if finish_reason == "length":
            raise ProviderError(
                f"{self.name} truncated the response at max_tokens; raise the budget",
                code="truncated",
                retryable=True,
            )
        if not content.strip():
            reasoning = message.get("reasoning_content") or message.get("reasoning") or ""
            raise ProviderError(
                f"{self.name} returned no content"
                + (" (reasoning only)" if reasoning else ""),
                code="empty_content",
                retryable=True,
            )

        usage_raw = body.get("usage") or {}
        input_tokens = int(usage_raw.get("prompt_tokens") or approximate_tokens(system + user))
        output_tokens = int(usage_raw.get("completion_tokens") or approximate_tokens(content))

        return LLMResult(
            data=_extract_json(content) if json_schema is not None or self.json_mode else {"text": content},
            raw_text=content,
            provider=self.name,
            model=self.model,
            usage=Usage(
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cost_usd=estimate_cost(input_tokens, output_tokens, self.in_price, self.out_price),
                latency_ms=latency,
            ),
        )


class AnthropicProvider:
    name = "anthropic"

    def __init__(self) -> None:
        self.api_key = settings.anthropic_api_key
        self.base_url = settings.anthropic_base_url.rstrip("/")
        self.model = settings.anthropic_model

    def available(self) -> bool:
        return bool(self.api_key)

    def complete(
        self,
        *,
        system: str,
        user: str,
        json_schema: dict | None = None,
        temperature: float = 0.2,
        max_tokens: int = 2400,
    ) -> LLMResult:
        if not self.available():
            raise ProviderError("anthropic is not configured", code="unconfigured")

        instruction = user
        if json_schema is not None:
            instruction = user + "\n\nReply with a single JSON object and nothing else."

        started = time.perf_counter()
        try:
            with httpx.Client(timeout=settings.ai_request_timeout) as client:
                response = client.post(
                    f"{self.base_url}/messages",
                    headers={
                        "x-api-key": self.api_key or "",
                        "anthropic-version": "2023-06-01",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": self.model,
                        "max_tokens": max_tokens,
                        "temperature": temperature,
                        "system": system,
                        "messages": [{"role": "user", "content": instruction}],
                    },
                )
        except httpx.HTTPError as exc:
            raise ProviderError(f"anthropic request failed: {exc}", code="network", retryable=True) from exc

        latency = int((time.perf_counter() - started) * 1000)
        if response.status_code >= 400:
            raise ProviderError(
                f"anthropic returned {response.status_code}: {response.text[:300]}",
                code="upstream_error",
                retryable=response.status_code >= 500 or response.status_code == 429,
            )
        body = response.json()
        text = "".join(part.get("text", "") for part in body.get("content", []))
        usage = body.get("usage", {})
        input_tokens = int(usage.get("input_tokens", approximate_tokens(system + user)))
        output_tokens = int(usage.get("output_tokens", approximate_tokens(text)))
        return LLMResult(
            data=_extract_json(text),
            raw_text=text,
            provider=self.name,
            model=self.model,
            usage=Usage(
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cost_usd=estimate_cost(input_tokens, output_tokens, 0.003, 0.015),
                latency_ms=latency,
            ),
        )


class GoogleProvider:
    name = "google"

    def __init__(self) -> None:
        self.api_key = settings.google_api_key
        self.base_url = settings.google_base_url.rstrip("/")
        self.model = settings.google_model

    def available(self) -> bool:
        return bool(self.api_key)

    def complete(
        self,
        *,
        system: str,
        user: str,
        json_schema: dict | None = None,
        temperature: float = 0.2,
        max_tokens: int = 2400,
    ) -> LLMResult:
        if not self.available():
            raise ProviderError("google is not configured", code="unconfigured")

        generation_config: dict[str, Any] = {
            "temperature": temperature,
            "maxOutputTokens": max_tokens,
        }
        if json_schema is not None:
            generation_config["responseMimeType"] = "application/json"

        started = time.perf_counter()
        try:
            with httpx.Client(timeout=settings.ai_request_timeout) as client:
                response = client.post(
                    f"{self.base_url}/models/{self.model}:generateContent",
                    params={"key": self.api_key},
                    json={
                        "systemInstruction": {"parts": [{"text": system}]},
                        "contents": [{"role": "user", "parts": [{"text": user}]}],
                        "generationConfig": generation_config,
                    },
                )
        except httpx.HTTPError as exc:
            raise ProviderError(f"google request failed: {exc}", code="network", retryable=True) from exc

        latency = int((time.perf_counter() - started) * 1000)
        if response.status_code >= 400:
            raise ProviderError(
                f"google returned {response.status_code}: {response.text[:300]}",
                code="upstream_error",
                retryable=response.status_code >= 500 or response.status_code == 429,
            )
        body = response.json()
        try:
            text = body["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError) as exc:
            raise ProviderError("google returned an unexpected body", code="bad_response") from exc

        meta = body.get("usageMetadata", {})
        input_tokens = int(meta.get("promptTokenCount", approximate_tokens(system + user)))
        output_tokens = int(meta.get("candidatesTokenCount", approximate_tokens(text)))
        return LLMResult(
            data=_extract_json(text),
            raw_text=text,
            provider=self.name,
            model=self.model,
            usage=Usage(
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cost_usd=estimate_cost(input_tokens, output_tokens, 0.0001, 0.0004),
                latency_ms=latency,
            ),
        )
