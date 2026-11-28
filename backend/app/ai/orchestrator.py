"""The AI orchestration service.

Routes each task to a provider based on task type, configured credentials,
privacy requirements and observed reliability; applies retries, timeouts and
fallbacks; validates structured output; records usage, cost and the exact prompt
version on an ``ai_jobs`` row.

If no model credential is configured the deterministic offline engine is used
and the job is marked ``degraded=True`` - it is never reported as model output.
"""

from __future__ import annotations

import json
import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable

from sqlalchemy.orm import Session

from app.ai import offline_engine
from app.ai.base import LLMProvider, LLMResult, ProviderError, Usage
from app.ai.prompts import PromptTemplate, get_prompt
from app.ai.providers.http_llm import AnthropicProvider, GoogleProvider, OpenAIChatProvider
from app.core.config import settings
from app.models.ai import AiJob
from app.models.base import JobStatus

logger = logging.getLogger("athena.ai")

TASK_PROMPTS: dict[str, str] = {
    "lesson_generation": "lesson.generate",
    "document_structuring": "intake.structure",
    "differentiation": "lesson.simplify",
    "assessment_generation": "assessment.generate",
    "tutoring": "tutor.answer",
    "translation": "translation.blocks",
    "translation_qa": "translation.qa",
}

OFFLINE_HANDLERS: dict[str, Callable[[dict[str, Any]], LLMResult]] = {
    "lesson_generation": offline_engine.generate_lesson,
    "document_structuring": offline_engine.structure_document,
    "differentiation": offline_engine.simplify_lesson,
    "assessment_generation": offline_engine.generate_assessment,
    "tutoring": offline_engine.tutor_answer,
    "translation": offline_engine.translate_segments,
    "translation_qa": offline_engine.translation_qa,
}

REQUIRED_KEYS: dict[str, list[str]] = {
    "lesson_generation": ["title", "blocks", "objectives"],
    "document_structuring": ["title", "blocks"],
    "differentiation": ["simpler_explanation"],
    "assessment_generation": ["items"],
    "tutoring": ["answer"],
    "translation": ["segments"],
    "translation_qa": ["score", "issues"],
}


@dataclass
class AIOutcome:
    data: dict[str, Any]
    provider: str
    model: str
    degraded: bool
    used_fallback: bool
    job_id: uuid.UUID
    usage: Usage = field(default_factory=Usage)
    quality_flags: list[str] = field(default_factory=list)

    @property
    def is_model_output(self) -> bool:
        return self.provider != offline_engine.PROVIDER_NAME


def build_provider_chain(privacy_local_only: bool = False) -> list[LLMProvider]:
    chain: list[LLMProvider] = []
    for key in settings.ai_provider_order:
        if key == "opencode" and settings.opencode_api_key:
            # The gateway wants one stable session per conversation and a client
            # specific user agent. A fresh id per chain build gives one session
            # per AI job, which is exactly one conversation.
            chain.append(
                OpenAIChatProvider(
                    name="opencode",
                    api_key=settings.opencode_api_key,
                    base_url=settings.opencode_base_url,
                    model=settings.opencode_model,
                    in_price=settings.opencode_in_price_per_1k,
                    out_price=settings.opencode_out_price_per_1k,
                    extra_headers={
                        "x-opencode-session": str(uuid.uuid4()),
                        "User-Agent": settings.opencode_user_agent,
                    },
                    reasoning_effort="low",
                )
            )
        elif key == "openai" and settings.openai_api_key:
            chain.append(
                OpenAIChatProvider(
                    name="openai",
                    api_key=settings.openai_api_key,
                    base_url=settings.openai_base_url,
                    model=settings.openai_chat_model,
                    in_price=0.00015,
                    out_price=0.0006,
                )
            )
        elif key == "anthropic":
            provider = AnthropicProvider()
            if provider.available():
                chain.append(provider)
        elif key == "google":
            provider = GoogleProvider()
            if provider.available():
                chain.append(provider)
        elif key == "deepseek" and settings.deepseek_api_key:
            chain.append(
                OpenAIChatProvider(
                    name="deepseek",
                    api_key=settings.deepseek_api_key,
                    base_url=settings.deepseek_base_url,
                    model=settings.deepseek_model,
                    in_price=0.00014,
                    out_price=0.00028,
                )
            )
        elif key == "ollama" and settings.ollama_base_url:
            chain.append(
                OpenAIChatProvider(
                    name="ollama",
                    api_key=None,
                    base_url=f"{settings.ollama_base_url.rstrip('/')}/v1",
                    model=settings.ollama_model,
                    json_mode=False,
                )
            )
    if privacy_local_only:
        chain = [p for p in chain if p.name in {"ollama"}]
    return chain


def provider_inventory() -> list[dict[str, Any]]:
    """What is configured right now - the honest source for the admin UI."""
    entries = []
    specs = [
        (
            "opencode",
            "OpenCode Go (DeepSeek V4.1 Flash)",
            bool(settings.opencode_api_key),
            "external",
            "llm,translation,embeddings",
        ),
        ("openai", "OpenAI", bool(settings.openai_api_key), "external", "llm,translation,tts,asr,embeddings,vision"),
        ("anthropic", "Anthropic", bool(settings.anthropic_api_key), "external", "llm"),
        ("google", "Google Gemini", bool(settings.google_api_key), "external", "llm,vision,translation"),
        ("deepseek", "DeepSeek", bool(settings.deepseek_api_key), "external", "llm,translation"),
        ("ollama", "Ollama (self-hosted)", bool(settings.ollama_base_url), "local", "llm,embeddings"),
        (offline_engine.PROVIDER_NAME, "Offline content engine", True, "local", "deterministic-content"),
    ]
    for key, name, configured, tier, caps in specs:
        entries.append(
            {
                "key": key,
                "display_name": name,
                "configured": configured,
                "privacy_tier": tier,
                "capabilities": [c for c in caps.split(",")],
            }
        )
    return entries


class Orchestrator:
    def __init__(self, db: Session) -> None:
        self.db = db

    # ------------------------------------------------------------------ jobs
    def _create_job(
        self,
        *,
        task: str,
        school_id: uuid.UUID | None,
        user_id: uuid.UUID | None,
        prompt: PromptTemplate | None,
        payload: dict[str, Any],
        entity_type: str | None,
        entity_id: str | None,
        idempotency_key: str | None,
        existing: AiJob | None = None,
    ) -> AiJob:
        if existing is not None:
            existing.status = JobStatus.RUNNING.value
            existing.task_name = task
            existing.prompt_key = prompt.key if prompt else None
            existing.prompt_version = prompt.version if prompt else None
            existing.input = _redact(payload)
            existing.started_at = _now()
            self.db.flush()
            return existing
        job = AiJob(
            school_id=school_id,
            kind=task,
            status=JobStatus.RUNNING.value,
            task_name=task,
            prompt_key=prompt.key if prompt else None,
            prompt_version=prompt.version if prompt else None,
            input=_redact(payload),
            created_by=user_id,
            entity_type=entity_type,
            entity_id=entity_id,
            idempotency_key=idempotency_key,
            started_at=None,
        )
        self.db.add(job)
        self.db.flush()
        return job

    def run(
        self,
        *,
        task: str,
        payload: dict[str, Any],
        school_id: uuid.UUID | None = None,
        user_id: uuid.UUID | None = None,
        entity_type: str | None = None,
        entity_id: str | None = None,
        idempotency_key: str | None = None,
        privacy_local_only: bool = False,
        max_tokens: int = 6000,
        temperature: float = 0.2,
        job: AiJob | None = None,
    ) -> AIOutcome:
        if task not in TASK_PROMPTS:
            raise ValueError(f"Unknown AI task '{task}'")

        prompt = get_prompt(TASK_PROMPTS[task])
        job = self._create_job(
            task=task,
            school_id=school_id if job is None else job.school_id,
            user_id=user_id if job is None else job.created_by,
            prompt=prompt,
            payload=payload,
            entity_type=entity_type if job is None else job.entity_type,
            entity_id=entity_id if job is None else job.entity_id,
            idempotency_key=idempotency_key,
            existing=job,
        )

        chain = build_provider_chain(privacy_local_only=privacy_local_only)
        attempts = 0
        last_error: str | None = None
        result: LLMResult | None = None
        used_fallback = False
        quality_flags: list[str] = []

        if settings.ai_mode == "offline":
            chain = []

        # Reasoning models can consume the token budget with hidden deliberation.
        # When a provider reports truncation we retry with more room rather than
        # repeating an attempt that is guaranteed to fail the same way.
        budget = max_tokens
        max_budget = 16000

        for provider in chain:
            for attempt in range(settings.ai_max_retries + 1):
                attempts += 1
                try:
                    rendered = _render(prompt, payload)
                    result = provider.complete(
                        system=rendered["system"],
                        user=rendered["user"],
                        json_schema=prompt.output_schema,
                        temperature=temperature,
                        max_tokens=budget,
                    )
                    _validate(result.data, REQUIRED_KEYS.get(task, []))
                    quality_flags.extend(_model_quality_flags(result.data, task))
                    break
                except ProviderError as exc:
                    last_error = f"{provider.name}: {exc.message}"
                    logger.warning("AI attempt failed", extra={"provider": provider.name, "task": task, "error": exc.message})
                    if exc.code in {"truncated", "empty_content"} and budget < max_budget:
                        budget = min(budget * 2, max_budget)
                        quality_flags.append(f"budget_escalated:{budget}")
                        continue
                    if not exc.retryable:
                        break
                    # Network and DNS blips are common on school connections; give
                    # them room to recover before falling back to a lesser provider.
                    if exc.code in {"network", "timeout"}:
                        time.sleep(min(1.5 * (2**attempt), 8.0))
                    else:
                        time.sleep(min(2**attempt * 0.4, 3.0))
                except Exception as exc:  # noqa: BLE001 - provider boundary
                    last_error = f"{provider.name}: {exc}"
                    logger.exception("AI provider crashed", extra={"provider": provider.name})
                    break
            if result is not None:
                break
            used_fallback = True

        if result is None:
            if not settings.offline_provider_enabled:
                job.status = JobStatus.FAILED.value
                job.error_code = "no_provider"
                job.error_message = last_error or "No AI provider is configured"
                self.db.flush()
                raise ProviderError(
                    "No AI provider is configured. Set an API key to enable generation.",
                    code="no_provider",
                )
            handler = OFFLINE_HANDLERS[task]
            result = handler(payload)
            used_fallback = True
            quality_flags.append("offline_provider")

        finished = time.time()
        job.status = JobStatus.SUCCEEDED.value
        job.provider = result.provider
        job.model = result.model
        job.output = _redact(result.data)
        job.result = {
            "degraded": result.degraded,
            "used_fallback": used_fallback,
            "quality_flags": quality_flags,
        }
        job.attempts = attempts
        job.used_fallback = used_fallback
        job.degraded = result.degraded
        job.input_tokens = result.usage.input_tokens
        job.output_tokens = result.usage.output_tokens
        job.cost_usd = result.usage.cost_usd
        job.latency_ms = result.usage.latency_ms
        job.progress = 100
        job.finished_at = _now()
        if last_error:
            job.error_message = last_error[:1000]
        self.db.flush()

        return AIOutcome(
            data=result.data,
            provider=result.provider,
            model=result.model,
            degraded=result.degraded,
            used_fallback=used_fallback,
            job_id=job.id,
            usage=result.usage,
            quality_flags=quality_flags,
        )

    # ------------------------------------------------------------- convenience
    def generate_lesson(self, *, payload: dict[str, Any], **kwargs) -> AIOutcome:
        return self.run(task="lesson_generation", payload=payload, **kwargs)

    def structure_document(self, *, payload: dict[str, Any], **kwargs) -> AIOutcome:
        return self.run(task="document_structuring", payload=payload, **kwargs)

    def simplify(self, *, payload: dict[str, Any], **kwargs) -> AIOutcome:
        return self.run(task="differentiation", payload=payload, **kwargs)

    def translate(self, *, payload: dict[str, Any], **kwargs) -> AIOutcome:
        return self.run(task="translation", payload=payload, **kwargs)

    def review_translation(self, *, payload: dict[str, Any], **kwargs) -> AIOutcome:
        return self.run(task="translation_qa", payload=payload, **kwargs)

    def tutor(self, *, payload: dict[str, Any], **kwargs) -> AIOutcome:
        return self.run(task="tutoring", payload=payload, **kwargs)


def _now():
    from app.core.security import utcnow

    return utcnow()


def _render(prompt: PromptTemplate, payload: dict[str, Any]) -> dict[str, str]:
    def fmt(value: Any) -> str:
        if isinstance(value, (dict, list)):
            return json.dumps(value, ensure_ascii=False, indent=1)
        return str(value)

    try:
        user = prompt.user.format(
            **{k: fmt(v) for k, v in payload.items() if not isinstance(v, str) or True}
        )
    except KeyError as exc:
        user = prompt.user + f"\n\n(payload: {json.dumps(payload, ensure_ascii=False)})"
        logger.debug("prompt placeholder missing: %s", exc)
    return {"system": prompt.system, "user": user}


def _validate(data: dict[str, Any], required: list[str]) -> None:
    if not isinstance(data, dict):
        raise ProviderError("Model output is not an object", code="invalid_schema", retryable=True)
    missing = [key for key in required if key not in data or data[key] in (None, "")]
    if missing:
        raise ProviderError(
            f"Model output missing keys: {', '.join(missing)}", code="invalid_schema", retryable=True
        )


def _model_quality_flags(data: dict[str, Any], task: str) -> list[str]:
    flags: list[str] = []
    if task in {"lesson_generation", "document_structuring"}:
        blocks = data.get("blocks") or []
        if not any(b.get("block_type") == "diagram" for b in blocks if isinstance(b, dict)):
            flags.append("no_diagram_block")
        if not any((b.get("accessibility") or {}).get("alt_text") for b in blocks if isinstance(b, dict)):
            flags.append("missing_alt_text")
    if task == "assessment_generation":
        items = data.get("items") or []
        if len(items) < 3:
            flags.append("few_items")
    return flags


SENSITIVE_KEYS = {"password", "hashed_password", "guardian_email", "email", "full_name"}


def _redact(payload: dict[str, Any]) -> dict[str, Any]:
    """Never persist direct identifiers in the AI job log."""
    redacted: dict[str, Any] = {}
    for key, value in (payload or {}).items():
        if key in SENSITIVE_KEYS:
            redacted[key] = "[redacted]"
        elif isinstance(value, dict):
            redacted[key] = _redact(value)
        elif isinstance(value, list):
            redacted[key] = [_redact(v) if isinstance(v, dict) else v for v in value]
        else:
            redacted[key] = value
    return redacted
