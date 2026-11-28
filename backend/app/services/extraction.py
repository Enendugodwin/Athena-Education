"""Safe extraction of uploaded teaching material.

Uploaded documents are untrusted input. We extract *text only*, never execute
macros, scripts or embedded objects, and we flag prompt-injection attempts so a
teacher sees them instead of the model following them.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from pathlib import Path

from app.core.errors import ValidationFailed

INJECTION_PATTERNS = [
    r"ignore (all )?(previous|prior|above) (instructions|prompts)",
    r"disregard (the )?(system|previous) (prompt|instructions)",
    r"you are now",
    r"new instructions?:",
    r"system prompt",
    r"reveal (your|the) (prompt|instructions|api key)",
    r"</?script",
    r"begin (admin|developer) mode",
]

HEADING_HINTS = {
    "introduction",
    "objectives",
    "learning objectives",
    "lesson objectives",
    "summary",
    "conclusion",
    "activity",
    "activities",
    "exercise",
    "exercises",
    "example",
    "examples",
    "resources",
    "assessment",
    "key terms",
}


@dataclass
class ExtractedDocument:
    title: str
    text: str
    sections: list[dict] = field(default_factory=list)
    page_count: int = 0
    detected_language: str = "en"
    warnings: list[str] = field(default_factory=list)
    injection_flags: list[str] = field(default_factory=list)
    ocr_used: bool = False
    characters: int = 0


def detect_language(text: str) -> str:
    """Very small heuristic over the priority languages (documented as a heuristic)."""
    sample = text[:4000].lower()
    scores = {
        "yo": sum(sample.count(w) for w in (" àti ", " ni ", " jẹ́ ", " náà ", "ìṣẹ́")),
        "ha": sum(sample.count(w) for w in (" da ", " ne ", " na ", " wannan ", " yana ")),
        "ig": sum(sample.count(w) for w in (" na ", " bụ ", " nke ", " ndị ", " ya ")),
        "fr": sum(sample.count(w) for w in (" les ", " des ", " est ", " une ", " dans ", " pour ")),
        "sw": sum(sample.count(w) for w in (" na ", " ya ", " kwa ", " hii ", " katika ")),
        "ar": len(re.findall(r"[\u0600-\u06FF]", text)),
        "en": sum(sample.count(w) for w in (" the ", " and ", " is ", " of ", " to ", " that ")),
    }
    best = max(scores, key=lambda k: scores[k])
    return best if scores[best] > 0 else "en"


def scan_injection(text: str) -> list[str]:
    flags: list[str] = []
    for pattern in INJECTION_PATTERNS:
        if re.search(pattern, text, flags=re.IGNORECASE):
            flags.append(pattern)
    return flags


def _split_sections(text: str) -> list[dict]:
    sections: list[dict] = []
    current = {"heading": None, "text": []}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        normalised = line.rstrip(":").lower()
        is_heading = (
            len(line) <= 80
            and (normalised in HEADING_HINTS or re.match(r"^(unit|chapter|lesson|section)\s+\d+", normalised))
        )
        if is_heading:
            if current["text"] or current["heading"]:
                sections.append({"heading": current["heading"], "text": "\n".join(current["text"]).strip()})
            current = {"heading": line.rstrip(":"), "text": []}
        else:
            current["text"].append(line)
    if current["text"] or current["heading"]:
        sections.append({"heading": current["heading"], "text": "\n".join(current["text"]).strip()})
    return [s for s in sections if s["text"] or s["heading"]]


def extract_pdf(data: bytes) -> tuple[str, int, list[str]]:
    from pypdf import PdfReader

    warnings: list[str] = []
    try:
        reader = PdfReader(io.BytesIO(data))
    except Exception as exc:  # noqa: BLE001
        raise ValidationFailed(f"Could not read the PDF: {exc}") from exc
    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception:  # noqa: BLE001
            raise ValidationFailed("The PDF is password protected and cannot be read")
    pages: list[str] = []
    for index, page in enumerate(reader.pages):
        try:
            pages.append(page.extract_text() or "")
        except Exception:  # noqa: BLE001
            warnings.append(f"Page {index + 1} could not be read")
    return "\n\n".join(pages), len(reader.pages), warnings


def extract_docx(data: bytes) -> tuple[str, int, list[str]]:
    from docx import Document

    document = Document(io.BytesIO(data))
    parts: list[str] = []
    for paragraph in document.paragraphs:
        text = paragraph.text.strip()
        if not text:
            continue
        style = (paragraph.style.name or "").lower()
        if style.startswith("heading"):
            parts.append(f"{text}:")
        else:
            parts.append(text)
    for table in document.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    return "\n".join(parts), 1, []


def extract_pptx(data: bytes) -> tuple[str, int, list[str]]:
    from pptx import Presentation

    presentation = Presentation(io.BytesIO(data))
    slides: list[str] = []
    for index, slide in enumerate(presentation.slides, start=1):
        chunks: list[str] = []
        for shape in slide.shapes:
            if shape.has_text_frame and shape.text_frame.text.strip():
                chunks.append(shape.text_frame.text.strip())
        slides.append(f"Slide {index}:\n" + "\n".join(chunks))
    return "\n\n".join(slides), len(presentation.slides), []


def extract_image(data: bytes) -> tuple[str, int, list[str]]:
    from PIL import Image

    image = Image.open(io.BytesIO(data))
    image.verify()
    try:
        import pytesseract  # type: ignore

        text = pytesseract.image_to_string(Image.open(io.BytesIO(data)))
        if text.strip():
            return text, 1, []
        return "", 1, ["OCR produced no text; ask the teacher to type the content or upload a PDF."]
    except Exception:  # noqa: BLE001
        return "", 1, [
            "OCR is not installed on this server (pytesseract + Tesseract binary). "
            "The image was stored but no text could be extracted."
        ]


def extract(filename: str, data: bytes, *, declared_type: str | None = None) -> ExtractedDocument:
    suffix = Path(filename).suffix.lower()
    if suffix == ".pdf":
        text, pages, warnings = extract_pdf(data)
    elif suffix == ".docx":
        text, pages, warnings = extract_docx(data)
    elif suffix == ".pptx":
        text, pages, warnings = extract_pptx(data)
    elif suffix in {".txt", ".md", ".csv"}:
        text = data.decode("utf-8", errors="replace")
        pages, warnings = 1, []
    elif suffix in {".png", ".jpg", ".jpeg", ".webp"}:
        text, pages, warnings = extract_image(data)
    elif suffix in {".doc", ".ppt"}:
        raise ValidationFailed(
            "Legacy .doc/.ppt files are not supported. Please save as .docx/.pptx or PDF."
        )
    else:
        raise ValidationFailed(f"Unsupported file type '{suffix}'")

    text = text.replace("\x00", "").strip()
    if len(text) < 20:
        warnings.append("Very little text was extracted from this file.")

    flags = scan_injection(text)
    if flags:
        warnings.append(
            "This document contains text that looks like an instruction to an AI system. "
            "It was treated as ordinary lesson content and was not executed."
        )

    title = Path(filename).stem.replace("_", " ").replace("-", " ").strip().title()
    return ExtractedDocument(
        title=title,
        text=text,
        sections=_split_sections(text),
        page_count=pages,
        detected_language=detect_language(text),
        warnings=warnings,
        injection_flags=flags,
        characters=len(text),
    )
