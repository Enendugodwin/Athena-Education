"""Deterministic diagram rendering.

A diffusion image of "the digestive system" is pretty but unlabelable: no text
inside it is selectable, translatable or readable by a screen reader, and it costs
money and latency per lesson. Educational diagrams are better served by structured
SVG rendered from the lesson's own data:

* every label is real text, so it can be translated and read aloud;
* it scales without blur on any projector or phone;
* it is generated in milliseconds with no provider, so it works offline;
* the block's existing ``alt_text`` remains the authoritative description.

A hosted text-to-image provider can still be used (see ``app/ai/images.py``); this
module is the default because it is always available and never lies about what it
depicts.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from xml.sax.saxutils import escape

WIDTH = 960
PADDING = 40
CARD_W = 240
CARD_H = 96
GAP = 28

INK = "#0f172a"
MUTED = "#5b6478"
LINE = "#c7d2fe"
BRAND = "#4f46e5"
BRAND_SOFT = "#eef2ff"
SURFACE = "#ffffff"
CANVAS = "#f8fafc"


@dataclass
class Node:
    label: str
    detail: str = ""


def _wrap(text: str, width: int, max_lines: int = 3) -> list[str]:
    words = str(text or "").split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if len(candidate) <= width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
            if len(lines) == max_lines:
                break
    if current and len(lines) < max_lines:
        lines.append(current)
    if len(lines) == max_lines and len(" ".join(words)) > sum(len(line) for line in lines) + len(lines) - 1:
        lines[-1] = lines[-1].rstrip(".") + "…"
    return lines or [""]


def _clean(value: object) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    return text.strip(" -–—•*:")


def _from_list(items: list, *, label_keys=("name", "stage", "organ", "term", "title")) -> list[Node]:
    nodes: list[Node] = []
    for item in items[:8]:
        if isinstance(item, dict):
            label = next((str(item[k]) for k in label_keys if item.get(k)), "")
            detail = next(
                (
                    str(item[k])
                    for k in ("role", "driver", "detail", "description", "note", "value")
                    if item.get(k)
                ),
                "",
            )
            if not label:
                label = ", ".join(f"{k}: {v}" for k, v in list(item.items())[:2])
            nodes.append(Node(_clean(label), _clean(detail)))
        else:
            nodes.append(Node(_clean(item)))
    return [n for n in nodes if n.label]


def nodes_from_block(
    *,
    topic: str,
    heading: str | None,
    body: str,
    structured: dict | None,
    alt_text: str = "",
    long_description: str = "",
) -> tuple[list[Node], str]:
    """Return (nodes, layout). Layout is 'flow' for sequences, 'grid' otherwise."""
    structured = structured or {}

    for key in ("stages", "organs", "steps", "sequence", "cycle"):
        value = structured.get(key)
        if isinstance(value, list) and value:
            return _from_list(value), "flow"

    for key in ("structures", "parts", "roles", "terms"):
        value = structured.get(key)
        if isinstance(value, list) and value:
            return _from_list(value), "grid"

    equation = structured.get("equation")
    if isinstance(equation, str) and equation.strip():
        half = len(equation) // 2
        return [Node("Reactants", equation[:half].strip()), Node("Products", equation[half:].strip())], "flow"

    pairs = structured.get("pairs")
    if isinstance(pairs, list) and pairs and isinstance(pairs[0], (list, tuple)) and len(pairs[0]) >= 2:
        return [Node(_clean(a), _clean(b)) for a, b in pairs[:8]], "grid"

    # Narrative descriptions often list parts in an order. Peel those out so an
    # anatomy paragraph still becomes a step diagram rather than one dense card.
    narrative = " ".join(part for part in (alt_text, long_description, body) if part)
    ordered = _ordered_parts(narrative)
    if len(ordered) >= 3:
        return ordered, "flow"

    # Otherwise: a readable card wall summarising the description.
    sentences = [
        s.strip()
        for s in re.split(r"(?<=[.!?])\s+", narrative or body or "")
        if len(s.strip()) > 24
    ]
    if sentences:
        return [Node(_clean(sentence)) for sentence in sentences[:6]], "grid"

    return [Node(heading or topic)], "grid"


ORDER_MARKERS = ("top to bottom", "bottom to top", "in order", "from left to right", "in sequence")


def _ordered_parts(text: str) -> list[Node]:
    """Split 'Top to bottom: a, b and c' into an ordered list of parts."""
    lowered = text.lower()
    marker = next((m for m in ORDER_MARKERS if m in lowered), None)
    if marker is None:
        return []
    tail = text[lowered.index(marker) + len(marker) :]
    tail = tail.lstrip(" :.-—")
    tail = re.split(r"(?<=[.!?])\s+", tail)[0]
    parts = [p.strip(" .;:") for p in re.split(r",|;|\band\b", tail) if p.strip(" .;:")]
    parts = [p for p in parts if 3 <= len(p) <= 64]
    return [Node(_clean(part)) for part in parts[:6]] if len(parts) >= 3 else []


def _text_lines(lines: list[str], x: int, y: int, *, size: int, weight: int, fill: str, anchor: str = "start") -> str:
    spans = []
    for index, line in enumerate(lines):
        dy = 0 if index == 0 else int(size * 1.35)
        spans.append(
            f'<tspan x="{x}" dy="{dy}" font-size="{size}" font-weight="{weight}" fill="{fill}">{escape(line)}</tspan>'
        )
    return f'<text x="{x}" y="{y}" text-anchor="{anchor}">' + "".join(spans) + "</text>"


def render(*, title: str, subtitle: str = "", nodes: list[Node], layout: str = "grid", footer: str = "") -> bytes:
    nodes = nodes[:8] or [Node(title)]
    if layout == "flow" and len(nodes) > 4:
        layout = "grid"

    if layout == "flow":
        columns = len(nodes)
        rows = 1
    else:
        columns = 2 if len(nodes) <= 4 else 3
        rows = (len(nodes) + columns - 1) // columns

    height = PADDING * 2 + 132 + rows * (CARD_H + GAP)
    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" width="{WIDTH}" height="{height}" '
        f'role="img" aria-labelledby="athena-title athena-desc">',
        f'<title id="athena-title">{escape(title)}</title>',
        f'<desc id="athena-desc">{escape(subtitle or " | ".join(n.label for n in nodes))}</desc>',
        f'<rect width="{WIDTH}" height="{height}" fill="{CANVAS}"/>',
        f'<rect x="0" y="0" width="{WIDTH}" height="8" fill="{BRAND}"/>',
    ]

    parts.append(_text_lines(_wrap(title, 62, 2), PADDING, 62, size=26, weight=700, fill=INK))
    if subtitle:
        parts.append(_text_lines(_wrap(subtitle, 96, 2), PADDING, 96, size=15, weight=400, fill=MUTED))

    grid_w = WIDTH - PADDING * 2
    cell_w = (grid_w - GAP * (columns - 1)) // columns
    start_y = 132

    for index, node in enumerate(nodes):
        row, col = divmod(index, columns)
        x = PADDING + col * (cell_w + GAP)
        y = start_y + row * (CARD_H + GAP)

        parts.append(
            f'<rect x="{x}" y="{y}" width="{cell_w}" height="{CARD_H}" rx="14" fill="{SURFACE}" '
            f'stroke="{LINE}" stroke-width="1.5"/>'
        )
        parts.append(f'<rect x="{x}" y="{y}" width="6" height="{CARD_H}" rx="3" fill="{BRAND}"/>')
        parts.append(
            f'<circle cx="{x + 30}" cy="{y + 30}" r="14" fill="{BRAND_SOFT}" stroke="{LINE}" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{x + 30}" y="{y + 35}" text-anchor="middle" font-size="13" font-weight="700" '
            f'fill="{BRAND}">{index + 1}</text>'
        )
        label_chars = max(8, int((cell_w - 66) / (15 * 0.54)))
        detail_chars = max(10, int((cell_w - 66) / (12 * 0.52)))
        label_lines = _wrap(node.label, label_chars, 2)
        parts.append(_text_lines(label_lines, x + 54, y + 34, size=15, weight=600, fill=INK))
        if node.detail:
            detail_lines = _wrap(node.detail, detail_chars, 2)
            parts.append(
                _text_lines(detail_lines, x + 54, y + 34 + len(label_lines) * 20 + 8, size=12, weight=400, fill=MUTED)
            )

        if layout == "flow" and index < len(nodes) - 1:
            ax = x + cell_w + 6
            ay = y + CARD_H // 2
            parts.append(
                f'<path d="M{ax} {ay} h{GAP - 14}" stroke="{BRAND}" stroke-width="2.5" '
                f'marker-end="url(#arrow)"/>'
            )

    if footer:
        parts.append(
            _text_lines(_wrap(footer, 110, 1), PADDING, height - 22, size=12, weight=400, fill=MUTED)
        )

    parts.insert(
        2,
        f'<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" '
        f'orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="{BRAND}"/></marker></defs>',
    )
    parts.append("</svg>")
    return "".join(parts).encode("utf-8")
