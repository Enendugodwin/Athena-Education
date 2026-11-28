"""Optional hosted text-to-image support.

The deterministic SVG renderer in ``app/services/diagrams.py`` is the default:
it is always available, needs no credential and produces text that a screen reader
can read. This module adds the interface for a hosted image model so a deployment
whose provider covers one can switch on photographs or illustrations.

Nothing here is used unless ``IMAGE_PROVIDER`` is configured *and* a key that
covers the model is present. When it is not, callers fall back to SVG and say so,
rather than presenting a placeholder as if it were generated art.
"""

from __future__ import annotations

import base64
import logging

import httpx

from app.core.config import settings

logger = logging.getLogger("athena.images")


class HostedImageProvider:
    def __init__(self) -> None:
        self.api_key = settings.image_api_key
        self.base_url = settings.image_base_url.rstrip("/")
        self.model = settings.image_model
        self.size = settings.image_size

    def available(self) -> bool:
        return bool(self.api_key and settings.image_provider != "none")

    @property
    def name(self) -> str:
        return settings.image_provider

    def generate(self, *, prompt: str, alt_text: str) -> tuple[bytes, str]:
        """Return (bytes, mime). Raises RuntimeError if unavailable or rejected."""
        if not self.available():
            raise RuntimeError("No hosted image provider is configured")

        with httpx.Client(timeout=settings.ai_request_timeout) as client:
            response = client.post(
                f"{self.base_url}/images/generations",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                    # Gateways behind an edge often reject generic agents.
                    "User-Agent": settings.opencode_user_agent,
                },
                json={
                    "model": self.model,
                    "prompt": prompt,
                    "size": self.size,
                    "n": 1,
                },
            )

        if response.status_code >= 400:
            raise RuntimeError(
                f"image provider returned {response.status_code}: {response.text[:200]}"
            )

        body = response.json()
        item = (body.get("data") or [{}])[0]
        if item.get("b64_json"):
            return base64.b64decode(item["b64_json"]), "image/png"
        if item.get("url"):
            with httpx.Client(timeout=settings.ai_request_timeout) as client:
                image = client.get(item["url"], follow_redirects=True)
            if image.status_code >= 400:
                raise RuntimeError("could not download the generated image")
            return image.content, image.headers.get("content-type", "image/png")
        raise RuntimeError("image provider returned no image")


def get_image_provider() -> HostedImageProvider | None:
    provider = HostedImageProvider()
    return provider if provider.available() else None
