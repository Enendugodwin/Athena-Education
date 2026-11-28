"""Photographs from the open web, with licences respected.

Diagrams stay as locally rendered SVG (no provider, no cost). This module adds
real photographs for topics where a picture genuinely helps — an actual villus,
a real leaf, a market scene — sourced from Wikimedia Commons, which publishes
licence and author metadata for every file.

Rules enforced here:

* only licences that permit reuse are accepted (public domain, CC0, CC BY, CC BY-SA);
* the author and licence travel with the image and are shown in the UI;
* nothing is stored without an attribution line, so a school can always say where
  a picture came from;
* if no acceptable result exists, no image is attached — never a placeholder
  presented as a photograph of the thing.
"""

from __future__ import annotations

import html
import logging
import re
from dataclasses import dataclass

import httpx

from app.core.config import settings

logger = logging.getLogger("athena.webimages")

COMMONS_API = "https://commons.wikimedia.org/w/api.php"

# Licences whose terms allow reuse in teaching material provided the author and
# licence are credited. Anything else (fair use, "all rights reserved", unclear)
# is rejected.
ACCEPTED_LICENCE = re.compile(r"^cc[- ]by(?:[- ]sa)?(?:[- ]\d(?:\.\d)?)?$")
REJECTED_TOKENS = ("nc", "nd")  # NonCommercial / NoDerivatives are not reusable here


def licence_is_acceptable(licence: str | None) -> bool:
    """True only for licences that allow reuse with attribution.

    NonCommercial and NoDerivatives variants are rejected explicitly: matching on a
    "CC BY-" prefix alone would silently admit them.
    """
    value = re.sub(r"\s+", " ", (licence or "").strip().lower())
    if not value:
        return False
    if value.startswith("cc0") or value.startswith("public domain") or value == "pd":
        return True
    suffix = value.replace("cc by", "", 1)
    if any(re.search(rf"[- ]{token}([- ]|$)", suffix) for token in REJECTED_TOKENS):
        return False
    return bool(ACCEPTED_LICENCE.match(value))


@dataclass
class WebImage:
    title: str
    description: str
    url: str
    thumb_url: str
    page_url: str
    licence: str
    author: str
    width: int = 0
    height: int = 0

    @property
    def credit(self) -> str:
        author = self.author or "Unknown author"
        return f"{author} · {self.licence} · Wikimedia Commons"


def _strip_html(value: str | None) -> str:
    if not value:
        return ""
    text = re.sub(r"<[^>]+>", " ", value)
    return html.unescape(re.sub(r"\s+", " ", text)).strip()


def _from_page(page: dict) -> WebImage | None:
    imageinfo = (page.get("imageinfo") or [{}])[0]
    meta = imageinfo.get("extmetadata") or {}
    licence = _strip_html(meta.get("LicenseShortName", {}).get("value"))
    if not licence_is_acceptable(licence):
        return None

    thumb = imageinfo.get("thumburl") or imageinfo.get("url")
    if not thumb:
        return None

    return WebImage(
        title=_strip_html(page.get("title", "")).removeprefix("File:"),
        description=_strip_html(meta.get("ImageDescription", {}).get("value"))[:400],
        url=imageinfo.get("url", thumb),
        thumb_url=thumb,
        page_url=imageinfo.get("descriptionurl", ""),
        licence=licence,
        author=_strip_html(meta.get("Artist", {}).get("value"))[:200],
        width=int(imageinfo.get("thumbwidth") or 0),
        height=int(imageinfo.get("thumbheight") or 0),
    )


def search(query: str, *, limit: int = 6) -> list[WebImage]:
    """Search Commons for a reusable photograph of `query`."""
    if not query.strip():
        return []
    params = {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrsearch": f"filetype:bitmap {query}",
        "gsrnamespace": "6",
        "gsrlimit": str(limit),
        "prop": "imageinfo",
        "iiprop": "url|extmetadata|size",
        "iiurlwidth": str(settings.web_image_width),
    }
    try:
        with httpx.Client(timeout=20) as client:
            response = client.get(
                COMMONS_API,
                params=params,
                headers={"User-Agent": settings.web_image_user_agent},
            )
    except httpx.HTTPError as exc:
        logger.warning("commons search failed: %s", exc)
        return []

    if response.status_code >= 400:
        logger.warning("commons search returned %s", response.status_code)
        return []

    pages = (response.json().get("query") or {}).get("pages") or {}
    ordered = sorted(pages.values(), key=lambda page: page.get("index", 0))
    images = [image for image in (_from_page(page) for page in ordered) if image]
    return images


def fetch(image: WebImage) -> tuple[bytes, str]:
    """Download the thumbnail and return (bytes, mime)."""
    with httpx.Client(timeout=45, follow_redirects=True) as client:
        response = client.get(
            image.thumb_url, headers={"User-Agent": settings.web_image_user_agent}
        )
    if response.status_code >= 400:
        raise RuntimeError(f"image download failed: {response.status_code}")
    if len(response.content) > settings.web_image_max_bytes:
        raise RuntimeError("image is larger than the configured limit")
    mime = response.headers.get("content-type", "image/jpeg").split(";")[0]
    if mime not in {"image/jpeg", "image/png", "image/webp"}:
        raise RuntimeError(f"unsupported image type {mime}")
    return response.content, mime


# Titles that usually duplicate what the SVG diagram already conveys, or that are
# not photographs of the topic at all.
PENALISED_WORDS = ("map", "chart", "graph", "diagram", "logo", "flag", "icon", "seal", "coat of arms")


def _relevance(image: WebImage, topic: str) -> float:
    """Prefer a photograph of the thing over an unrelated sharing of a keyword."""
    text = f"{image.title} {image.description}".lower()
    words = [w for w in re.findall(r"[a-z]{4,}", topic.lower()) if w]
    score = sum(1.0 for word in words if word in text)
    if any(word in image.title.lower() for word in PENALISED_WORDS):
        score -= 2.0
    if image.width and image.height and image.width > image.height:
        score += 0.3
    return score


def best_for_topic(topic: str, *, extra_terms: str | None = None) -> WebImage | None:
    """Pick the most relevant acceptable photograph, not merely the first."""
    query = topic if not extra_terms else f"{topic} {extra_terms}"
    candidates = [image for image in search(query) if not image.width or image.width >= 400]
    if not candidates:
        return None
    ranked = sorted(candidates, key=lambda image: _relevance(image, topic), reverse=True)
    return ranked[0]
