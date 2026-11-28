"""Speech synthesis and transcription adapters."""

from __future__ import annotations

import httpx

from app.core.config import settings


class OpenAITTS:
    name = "openai"

    def available(self) -> bool:
        return bool(settings.openai_api_key)

    def synthesize(self, *, text: str, language: str, voice: str | None = None) -> tuple[bytes, str]:
        if not self.available():
            raise RuntimeError("OPENAI_API_KEY is not configured")
        with httpx.Client(timeout=settings.ai_request_timeout) as client:
            response = client.post(
                f"{settings.openai_base_url.rstrip('/')}/audio/speech",
                headers={
                    "Authorization": f"Bearer {settings.openai_api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": settings.openai_tts_model,
                    "voice": voice or settings.openai_tts_voice,
                    "input": text[:4000],
                    "response_format": "mp3",
                },
            )
        if response.status_code >= 400:
            raise RuntimeError(f"TTS request failed: {response.status_code} {response.text[:200]}")
        return response.content, "audio/mpeg"


def get_tts_provider():
    provider = OpenAITTS()
    return provider if provider.available() else None


def tts_available() -> bool:
    return get_tts_provider() is not None
