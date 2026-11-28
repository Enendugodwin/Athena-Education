"""Provider adapter contract tests (no network, no credentials).

These pin down the wire format the OpenCode Go gateway requires: a client-specific
User-Agent and a stable ``x-opencode-session`` per conversation. Getting either
wrong produced real 403/400 responses during setup, so they are asserted here
rather than left to a live smoke test.
"""

from __future__ import annotations

import json
import uuid

import httpx
import pytest

from app.ai.providers import http_llm
from app.ai.providers.http_llm import OpenAIChatProvider


class Recorder:
    """Captures the outgoing request and returns a canned OpenAI-shaped body."""

    def __init__(self, status_code: int = 200, body: dict | None = None) -> None:
        self.status_code = status_code
        self.body = body or {
            "choices": [{"message": {"content": json.dumps({"ok": True})}}],
            "usage": {"prompt_tokens": 12, "completion_tokens": 7},
        }
        self.request: httpx.Request | None = None

    def __call__(self, client_self, method, url, **kwargs):  # mimics httpx.Client.post
        self.request = httpx.Request(method, url, headers=kwargs.get("headers"), json=kwargs.get("json"))
        return httpx.Response(self.status_code, json=self.body, request=self.request)


def _patch_post(monkeypatch, recorder):
    def fake_post(self, url, **kwargs):
        return recorder(self, "POST", url, **kwargs)

    monkeypatch.setattr(httpx.Client, "post", fake_post)


def test_opencode_adapter_sends_session_and_user_agent(monkeypatch):
    recorder = Recorder()
    _patch_post(monkeypatch, recorder)

    session = str(uuid.uuid4())
    provider = OpenAIChatProvider(
        name="opencode",
        api_key="oc_sk_test",
        base_url="https://opencode.ai/inference/go/v1",
        model="deepseek-v4.1-flash",
        extra_headers={"x-opencode-session": session, "User-Agent": "athena/1.0"},
    )

    result = provider.complete(system="s", user="u", json_schema={"type": "object"})

    assert recorder.request is not None
    headers = recorder.request.headers
    assert headers["authorization"] == "Bearer oc_sk_test"
    assert headers["x-opencode-session"] == session
    assert headers["user-agent"] == "athena/1.0"

    payload = json.loads(recorder.request.content)
    assert payload["model"] == "deepseek-v4.1-flash"
    assert payload["response_format"] == {"type": "json_object"}
    assert payload["messages"][0]["role"] == "system"

    assert str(recorder.request.url) == "https://opencode.ai/inference/go/v1/chat/completions"
    assert result.provider == "opencode"
    assert result.data == {"ok": True}
    assert result.usage.input_tokens == 12


def test_chain_gives_each_run_a_fresh_session(monkeypatch):
    """One chain build == one conversation, so two runs must not share a session."""
    from app.ai import orchestrator

    monkeypatch.setattr(orchestrator.settings, "opencode_api_key", "oc_sk_test", raising=False)
    monkeypatch.setattr(orchestrator.settings, "opencode_model", "deepseek-v4.1-flash", raising=False)

    first = [p for p in orchestrator.build_provider_chain() if p.name == "opencode"]
    second = [p for p in orchestrator.build_provider_chain() if p.name == "opencode"]
    assert first and second
    assert first[0].extra_headers["x-opencode-session"] != second[0].extra_headers["x-opencode-session"]
    assert first[0].extra_headers["User-Agent"] == "athena/1.0"


def test_chain_omits_opencode_without_a_key(monkeypatch):
    from app.ai import orchestrator

    monkeypatch.setattr(orchestrator.settings, "opencode_api_key", "", raising=False)
    assert not [p for p in orchestrator.build_provider_chain() if p.name == "opencode"]


def test_usage_is_recorded_from_provider_metadata(monkeypatch):
    recorder = Recorder(
        body={
            "choices": [{"message": {"content": json.dumps({"segments": []})}}],
            "usage": {"prompt_tokens": 1000, "completion_tokens": 500},
        }
    )
    _patch_post(monkeypatch, recorder)
    provider = OpenAIChatProvider(
        name="opencode",
        api_key="oc_sk_test",
        base_url="https://opencode.ai/inference/go/v1",
        model="deepseek-v4.1-flash",
        in_price=0.00012,
        out_price=0.00048,
    )
    result = provider.complete(system="s", user="u", json_schema={"type": "object"})
    assert result.usage.input_tokens == 1000
    assert result.usage.output_tokens == 500
    assert result.usage.cost_usd == pytest.approx(0.00012 + 0.00024)


def test_upstream_4xx_is_not_retried_and_5xx_is(monkeypatch):
    from app.ai.base import ProviderError

    recorder = Recorder(status_code=402, body={"error": {"message": "Insufficient balance"}})
    _patch_post(monkeypatch, recorder)
    provider = OpenAIChatProvider(
        name="opencode", api_key="k", base_url="https://opencode.ai/inference/go/v1", model="m"
    )
    with pytest.raises(ProviderError) as excinfo:
        provider.complete(system="s", user="u", json_schema={"type": "object"})
    assert excinfo.value.retryable is False
    assert "402" in excinfo.value.message

    recorder = Recorder(status_code=503, body={})
    _patch_post(monkeypatch, recorder)
    with pytest.raises(ProviderError) as excinfo:
        provider.complete(system="s", user="u", json_schema={"type": "object"})
    assert excinfo.value.retryable is True


def test_non_json_output_is_treated_as_a_retryable_failure(monkeypatch):
    from app.ai.base import ProviderError

    recorder = Recorder(body={"choices": [{"message": {"content": "not json at all"}}]})
    _patch_post(monkeypatch, recorder)
    provider = OpenAIChatProvider(
        name="opencode", api_key="k", base_url="https://opencode.ai/inference/go/v1", model="m"
    )
    with pytest.raises(ProviderError) as excinfo:
        provider.complete(system="s", user="u", json_schema={"type": "object"})
    assert excinfo.value.code == "invalid_json"
    assert excinfo.value.retryable is True


def test_provider_inventory_lists_opencode(monkeypatch):
    from app.ai import orchestrator

    monkeypatch.setattr(orchestrator.settings, "opencode_api_key", "oc_sk_test", raising=False)
    entry = next(p for p in orchestrator.provider_inventory() if p["key"] == "opencode")
    assert entry["configured"] is True
    assert "llm" in entry["capabilities"]
    assert entry["privacy_tier"] == "external"
