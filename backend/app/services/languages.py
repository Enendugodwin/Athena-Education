"""Language capability resolution.

Declared capability (what has been validated for a language) and effective
availability (what this deployment can actually do right now) are deliberately
separate values. The API never conflates them.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.orchestrator import build_provider_chain, provider_inventory
from app.core.config import settings
from app.models.base import Capability, SupportLevel
from app.models.language import Language, LanguageCapability

LEVEL_ORDER = {
    SupportLevel.NONE.value: 0,
    SupportLevel.LEVEL_1.value: 1,
    SupportLevel.LEVEL_2.value: 2,
    SupportLevel.LEVEL_3.value: 3,
}


@dataclass
class CapabilityView:
    language_code: str
    capability: str
    declared_level: str
    declared_provider: str | None
    reviewer_count: int
    quality_note: str | None
    available_now: bool
    availability_note: str


def _mt_available() -> tuple[bool, str]:
    chain = build_provider_chain()
    if any(p.name in {"openai", "anthropic", "google", "deepseek", "ollama"} for p in chain):
        return True, "A language model provider is configured."
    return False, "No translation-capable provider is configured; only the offline glossary demo is available."


def _tts_available() -> tuple[bool, str]:
    if settings.openai_api_key:
        return True, "OpenAI text-to-speech is configured."
    return False, "No text-to-speech provider is configured (set OPENAI_API_KEY)."


def _asr_available() -> tuple[bool, str]:
    if settings.openai_api_key:
        return True, "OpenAI speech-to-text is configured."
    return False, "No speech-recognition provider is configured (set OPENAI_API_KEY)."


def effective_availability(capability: str) -> tuple[bool, str]:
    match capability:
        case Capability.TEXT_TRANSLATION:
            return _mt_available()
        case Capability.TEXT_TO_SPEECH:
            return _tts_available()
        case Capability.SPEECH_RECOGNITION:
            return _asr_available()
        case Capability.CONTENT_VALIDATION:
            return True, "Human review workflow is available; reviewer coverage depends on the language."
        case Capability.SIGN_LANGUAGE:
            return True, "Verified sign-language assets only; none are AI generated."
        case Capability.HUMAN_REVIEWERS:
            return True, "Reviewer workflow is available."
    return False, "Unknown capability"


def language_overview(db: Session, code: str) -> dict | None:
    language = db.get(Language, code)
    if language is None:
        return None
    rows = db.scalars(
        select(LanguageCapability).where(LanguageCapability.language_code == code)
    ).all()
    capabilities = []
    for row in rows:
        available, note = effective_availability(row.capability)
        capabilities.append(
            CapabilityView(
                language_code=code,
                capability=row.capability,
                declared_level=row.level,
                declared_provider=row.provider,
                reviewer_count=row.reviewer_count,
                quality_note=row.quality_note,
                available_now=available,
                availability_note=note,
            )
        )
    declared_levels = [LEVEL_ORDER.get(c.declared_level, 0) for c in capabilities]
    has_tts = any(
        c.capability == Capability.TEXT_TO_SPEECH and LEVEL_ORDER.get(c.declared_level, 0) >= 2
        for c in capabilities
    )
    has_validation = any(
        c.capability == Capability.CONTENT_VALIDATION and LEVEL_ORDER.get(c.declared_level, 0) >= 3
        for c in capabilities
    )
    if has_validation and has_tts:
        support_level = SupportLevel.LEVEL_3.value
    elif has_tts:
        support_level = SupportLevel.LEVEL_2.value
    elif max(declared_levels or [0]) >= 1:
        support_level = SupportLevel.LEVEL_1.value
    else:
        support_level = SupportLevel.NONE.value

    return {
        "code": language.code,
        "name": language.name,
        "native_name": language.native_name,
        "bcp47": language.bcp47,
        "script": language.script,
        "direction": language.direction,
        "region": language.region,
        "is_priority": language.is_priority,
        "support_level": support_level,
        "capabilities": [c.__dict__ for c in capabilities],
        "providers": provider_inventory(),
    }


def supported_languages(db: Session, *, minimum_level: str | None = None) -> list[dict]:
    languages = db.scalars(select(Language).order_by(Language.sort_order, Language.name)).all()
    out: list[dict] = []
    for language in languages:
        overview = language_overview(db, language.code)
        if overview is None:
            continue
        if minimum_level and LEVEL_ORDER.get(overview["support_level"], 0) < LEVEL_ORDER[minimum_level]:
            continue
        out.append(
            {
                "code": overview["code"],
                "name": overview["name"],
                "native_name": overview["native_name"],
                "direction": overview["direction"],
                "is_priority": overview["is_priority"],
                "support_level": overview["support_level"],
            }
        )
    return out


def assert_can_translate(code: str) -> None:
    from app.core.errors import CapabilityUnavailable

    available, note = _mt_available()
    if not available and not settings.offline_provider_enabled:
        raise CapabilityUnavailable(f"Translation into '{code}' is not available: {note}")
