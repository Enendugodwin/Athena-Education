"""Deterministic, explainable assessment grading.

No AI is used to grade. Every item type has an explicit rule so a teacher can
always explain a mark to a learner.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.models.learning import AssessmentItem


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
    text = re.sub(r"[^\w]+", " ", str(value or "").casefold(), flags=re.UNICODE)
    return re.sub(r"\s+", " ", text).strip()


def _tokens(value: str) -> set[str]:
    return {t for t in _norm(value).split() if len(t) > 1}


def _contains(answer: str, phrase: str) -> bool:
    normal_answer, normal_phrase = f" {_norm(answer)} ", _norm(phrase)
    return bool(normal_phrase) and f" {normal_phrase} " in normal_answer


def grade_item(item: AssessmentItem, answer: object) -> ItemResult:
    expected = item.correct_answer or {}
    given_text = "" if answer is None else (
        ", ".join(", ".join(str(part) for part in value) if isinstance(value, list) else str(value) for value in answer)
        if isinstance(answer, list)
        else str(answer)
    )
    aliases = list(item.accepted_answers or []) + list(expected.get("accepted_answers", []))
    policy = getattr(item, "partial_credit_policy", "proportional")

    if item.item_type in {"multiple_choice", "true_false"}:
        expected_value = _norm(expected.get("value"))
        given_value = _norm(given_text)
        correct = bool(given_value) and given_value in {_norm(v) for v in [expected_value, *aliases] if v}
        feedback = item.explanation or ("Correct." if correct else "That option is not the best answer.")
        awarded = item.points if correct else 0.0

    elif item.item_type == "short_answer":
        keywords = [str(k).lower() for k in expected.get("keywords", [])]
        accepted = [*aliases, expected.get("value", "")]
        exact_match = any(_norm(candidate) and _norm(candidate) == _norm(given_text) for candidate in accepted)
        rubric = list(item.rubric or [])
        met: list[str] = []
        possible = 0.0
        earned = 0.0
        if rubric:
            for criterion in rubric:
                points = float(criterion.get("points", 0))
                possible += points
                phrase_hits = [
                    _contains(given_text, phrase)
                    for phrase in [*criterion.get("keywords", []), *criterion.get("accepted_answers", [])]
                ]
                mode = criterion.get("match_mode", "any")
                criterion_met = bool(phrase_hits) and (all(phrase_hits) if mode == "all" else any(phrase_hits))
                if criterion_met:
                    earned += points
                    met.append(str(criterion.get("description", "criterion")))
            if exact_match:
                earned = item.points
            correct = bool(given_text.strip()) and earned >= item.points - 0.001
            awarded = item.points if policy == "all_or_nothing" and not correct else earned
            feedback = item.explanation or (
                f"Rubric: {awarded:g}/{item.points:g} points. "
                + (f"Met: {', '.join(met)}." if met else "Add the missing key idea(s).")
            )
        else:
            hits = sum(1 for keyword in keywords if _contains(given_text, keyword))
            ratio = hits / len(keywords) if keywords else 0.0
            correct = bool(given_text.strip()) and (exact_match or (bool(keywords) and ratio >= 1.0))
            awarded = item.points if exact_match else round(item.points * ratio, 3)
            if policy == "all_or_nothing":
                awarded = item.points if correct else 0.0
            feedback = item.explanation or (
                f"You earned {awarded:g}/{item.points:g} points from the accepted answers and key ideas."
            )

    elif item.item_type == "matching":
        pairs = expected.get("pairs", [])
        given_pairs = answer if isinstance(answer, list) else []
        matched = 0
        for given, pair in zip(given_pairs, pairs, strict=False):
            expected_value = pair[1] if isinstance(pair, (list, tuple)) and len(pair) > 1 else pair
            if isinstance(given, (list, tuple)) and isinstance(pair, (list, tuple)):
                is_match = len(given) > 1 and _norm(given[0]) == _norm(pair[0]) and _norm(given[1]) == _norm(pair[1])
            else:
                is_match = _norm(given) == _norm(expected_value)
            matched += int(is_match)
        ratio = matched / len(pairs) if pairs else 0.0
        correct = ratio == 1.0
        awarded = round(item.points * ratio, 3)
        if policy == "all_or_nothing":
            awarded = item.points if correct else 0.0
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
        expected=str(
            expected.get("value")
            or expected.get("keywords")
            or expected.get("sequence")
            or [criterion.get("description") for criterion in (item.rubric or [])]
        ),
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
