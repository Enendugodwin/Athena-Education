"""Deterministic, explainable assessment grading.

No AI is used to grade. Every item type has an explicit rule so a teacher can
always explain a mark to a learner.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.models.learning import AssessmentItem

STOPWORD_TOLERANCE = 0.5


@dataclass
class ItemResult:
    item_id: str
    ordinal: int
    correct: bool
    awarded: float
    points: float
    expected: str
    given: str
    feedback: str
    topic_tag: str | None


def _norm(value: object) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip().lower()


def _tokens(value: str) -> set[str]:
    return {t for t in re.findall(r"[a-zà-ÿ0-9']+", value.lower()) if len(t) > 2}


def grade_item(item: AssessmentItem, answer: object) -> ItemResult:
    expected = item.correct_answer or {}
    given_text = "" if answer is None else (", ".join(answer) if isinstance(answer, list) else str(answer))

    if item.item_type in {"multiple_choice", "true_false"}:
        expected_value = _norm(expected.get("value"))
        given_value = _norm(given_text)
        correct = bool(expected_value) and expected_value == given_value
        feedback = item.explanation or ("Correct." if correct else "That option is not the best answer.")
        awarded = item.points if correct else 0.0

    elif item.item_type == "short_answer":
        keywords = [str(k).lower() for k in expected.get("keywords", [])]
        alternative = _norm(expected.get("value"))
        given_tokens = _tokens(given_text)
        hits = sum(1 for k in keywords if k.lower() in given_text.lower() or k.lower() in given_tokens)
        ratio = hits / len(keywords) if keywords else 0.0
        correct = bool(given_text.strip()) and bool(
            ratio >= STOPWORD_TOLERANCE or (alternative and alternative == _norm(given_text))
        )
        awarded = round(item.points * min(1.0, ratio if keywords else (1.0 if correct else 0.0)), 3)
        if correct:
            awarded = item.points
        feedback = item.explanation or (
            "Good - you named enough of the key ideas." if correct else "Include the key ideas from the lesson."
        )

    elif item.item_type == "matching":
        pairs = expected.get("pairs", [])
        given_pairs = answer if isinstance(answer, list) else []
        matched = sum(1 for a, b in zip(given_pairs, pairs, strict=False) if _norm(a) == _norm(b))
        ratio = matched / len(pairs) if pairs else 0.0
        correct = ratio == 1.0
        awarded = round(item.points * ratio, 3)
        feedback = item.explanation or f"{matched} of {len(pairs)} pairs matched."

    elif item.item_type == "ordering":
        sequence = expected.get("sequence", [])
        given_sequence = answer if isinstance(answer, list) else []
        correct = [_norm(x) for x in given_sequence] == [_norm(x) for x in sequence]
        awarded = item.points if correct else 0.0
        feedback = item.explanation or ("Correct order." if correct else "The order is not correct yet.")

    else:
        correct, awarded = False, 0.0
        feedback = "This item type cannot be graded automatically."

    return ItemResult(
        item_id=str(item.id),
        ordinal=item.ordinal,
        correct=correct,
        awarded=awarded,
        points=item.points,
        expected=str(expected.get("value") or expected.get("keywords") or expected.get("sequence") or ""),
        given=given_text,
        feedback=feedback,
        topic_tag=item.topic_tag,
    )


def grade_submission(items: list[AssessmentItem], answers: dict) -> tuple[list[ItemResult], float, float]:
    results: list[ItemResult] = []
    for item in items:
        answer = answers.get(str(item.id))
        if answer is None:
            answer = answers.get(item.ordinal)  # tolerate ordinal-keyed payloads from offline clients
        results.append(grade_item(item, answer))
    score = round(sum(r.awarded for r in results), 3)
    max_score = round(sum(r.points for r in results), 3)
    return results, score, max_score
