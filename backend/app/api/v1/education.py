"""Education Intelligence API: indicators, trends, comparisons, gaps, insights, analyst."""

from __future__ import annotations

import re
import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.ai.orchestrator import Orchestrator
from app.core.db import owner_session
from app.core.deps import CurrentPrincipal, DbSession, PlatformAdmin, TeacherOrAdmin
from app.core.errors import AppError, NotFound
from app.models.base import UserRole
from app.models.education import AnalystQuery, IndicatorCatalog
from app.services import education_analytics as analytics
from app.services import education_ingest

router = APIRouter(prefix="/education", tags=["education-intelligence"])



INDICATOR_HINTS = {
    "no_formal_education_share": ("no formal education", "without schooling"),
    "some_formal_education_share": ("some formal education", "formal schooling", "participation"),
    "learning_adjusted_years": ("learning-adjusted", "learning adjusted", "years of school", "learning outcome"),
    "primary_net_enrolment_female": ("primary", "female"),
    "primary_net_enrolment_male": ("primary", "male"),
    "secondary_net_enrolment_female": ("secondary", "female"),
    "secondary_net_enrolment_male": ("secondary", "male"),
    "tertiary_gross_enrolment_female": ("tertiary", "female", "university"),
    "tertiary_gross_enrolment_male": ("tertiary", "male", "university"),
    "out_of_school_male": ("out-of-school", "out of school", "male"),
    "out_of_school_female": ("out-of-school", "out of school", "female"),
}


class AnalystRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    country_codes: list[str] = Field(default_factory=list, max_length=6)


def _detect_indicator(question: str) -> str | None:
    text = question.lower()
    best: tuple[int, str] | None = None
    for code, hints in INDICATOR_HINTS.items():
        score = sum(1 for hint in hints if hint in text)
        if score and (best is None or score > best[0]):
            best = (score, code)
    return best[1] if best else None


def _detect_countries(db, question: str) -> list[str]:
    text = question.lower()
    rows = db.scalars(
        select(__import__("app.models.education", fromlist=["CountryCatalog"]).CountryCatalog)
        .where(__import__("app.models.education", fromlist=["CountryCatalog"]).CountryCatalog.is_country.is_(True))
        .order_by(func.length(__import__("app.models.education", fromlist=["CountryCatalog"]).CountryCatalog.country_name).desc())
    ).all()
    found: list[str] = []
    for row in rows:
        if row.country_name.lower() in text and row.country_code not in found:
            found.append(row.country_code)
    return found[:5]


def _detect_years(question: str) -> tuple[int | None, int | None]:
    years = [int(m) for m in re.findall(r"\b(18\d{2}|19\d{2}|20\d{2})\b", question)]
    if len(years) >= 2:
        return min(years), max(years)
    if len(years) == 1:
        return years[0], years[0]
    return None, None


@router.get("/overview")
def overview(principal: TeacherOrAdmin, db: DbSession) -> dict:
    return analytics.overview(db)


@router.get("/indicators")
def indicators(principal: CurrentPrincipal, db: DbSession) -> list[dict]:
    return analytics.list_indicator_rows(db)


@router.get("/indicators/{indicator_code}")
def indicator_detail(indicator_code: str, principal: CurrentPrincipal, db: DbSession) -> dict:
    row = db.scalar(select(IndicatorCatalog).where(IndicatorCatalog.indicator_code == indicator_code))
    if row is None:
        raise NotFound("Indicator not found")
    count = db.scalar(
        select(func.count()).select_from(
            __import__("app.models.education", fromlist=["EducationObservation"]).EducationObservation
        ).where(
            __import__("app.models.education", fromlist=["EducationObservation"]).EducationObservation.indicator_id
            == row.id
        )
    )
    return {
        "indicator_code": row.indicator_code,
        "indicator_name": row.indicator_name,
        "description": row.description or row.definition,
        "category": row.category,
        "unit": row.unit,
        "measurement_type": row.measurement_type,
        "sex_disaggregation": row.sex_disaggregation,
        "observations": int(count or 0),
    }


@router.get("/countries")
def countries(
    principal: CurrentPrincipal,
    db: DbSession,
    q: Annotated[str | None, Query(max_length=80)] = None,
    only_countries: bool = True,
    limit: Annotated[int, Query(ge=1, le=500)] = 300,
) -> list[dict]:
    return analytics.search_countries(db, query=q, only_countries=only_countries, limit=limit)


@router.get("/trends")
def trends(
    principal: TeacherOrAdmin,
    db: DbSession,
    indicator: Annotated[str, Query(max_length=64)],
    country: Annotated[list[str], Query()] = [],
    year_from: Annotated[int | None, Query(ge=1800, le=2100)] = None,
    year_to: Annotated[int | None, Query(ge=1800, le=2100)] = None,
) -> dict:
    return analytics.series(
        db, country_codes=country, indicator_code=indicator, year_from=year_from, year_to=year_to
    )


@router.get("/comparisons")
def comparisons(
    principal: TeacherOrAdmin,
    db: DbSession,
    indicator: Annotated[str, Query(max_length=64)],
    country: Annotated[list[str], Query(min_length=1)],
    year: Annotated[int | None, Query(ge=1800, le=2100)] = None,
) -> dict:
    if len(country) > 5:
        raise AppError("Compare at most five countries/entities", code="too_many_countries", status_code=422)
    return analytics.comparisons(db, country_codes=country, indicator_code=indicator, year=year)


@router.get("/gender-gaps")
def gender_gaps(
    principal: TeacherOrAdmin,
    db: DbSession,
    country: Annotated[str, Query(min_length=3, max_length=16)],
    level: Annotated[str, Query(max_length=40)] = "primary_net_enrolment",
    year_from: Annotated[int | None, Query(ge=1800, le=2100)] = None,
) -> dict:
    return analytics.gender_gaps(db, country_code=country, level=level, year_from=year_from)


@router.get("/insights")
def insights(principal: TeacherOrAdmin, db: DbSession, refresh: bool = False) -> dict:
    from app.models.education import IndicatorInsight

    existing = list(db.scalars(select(IndicatorInsight).order_by(IndicatorInsight.magnitude)).all())
    if refresh or not existing:
        data = analytics.compute_insights(db)
        return {"generated": True, "insights": data}
    return {
        "generated": False,
        "insights": [
            {
                "id": str(i.id),
                "insight_type": i.insight_type,
                "title": i.title,
                "description": i.description,
                "magnitude": i.magnitude,
                "years": i.years,
                "methodology": i.methodology,
                "confidence": i.confidence,
                "observation_ids": i.observation_ids,
            }
            for i in existing
        ],
    }


@router.get("/datasets")
def datasets(principal: CurrentPrincipal, db: DbSession) -> list[dict]:
    return analytics.dataset_quality(db)


@router.get("/datasets/{dataset_name}/quality-report")
def quality_report(dataset_name: str, principal: CurrentPrincipal, db: DbSession) -> dict:
    for row in analytics.dataset_quality(db):
        if row["dataset_name"] == dataset_name:
            return row
    raise NotFound("Dataset not found")


class ImportRequest(BaseModel):
    directory: str = Field(default="datasets", max_length=400)
    dry_run: bool = False


@router.post("/datasets/import", status_code=status.HTTP_202_ACCEPTED)
def import_datasets(payload: ImportRequest, principal: PlatformAdmin) -> dict:
    """Re-import from a directory on the server. Student and teacher roles cannot."""
    from pathlib import Path

    root = Path(payload.directory)
    if not root.exists():
        raise NotFound(f"Dataset directory not found: {payload.directory}")

    reports = []
    with owner_session() as db:
        indicators = education_ingest.ensure_catalog(db)
        paths = {
            key: root / spec["file"]
            for key, spec in education_ingest.DATASETS.items()
            if (root / spec["file"]).exists()
        }
        code_index = education_ingest.build_code_index(paths)
        for key, path in paths.items():
            report = education_ingest.ingest_dataset(
                db,
                key=key,
                path=path,
                code_index=code_index,
                indicators=indicators,
                dry_run=payload.dry_run,
            )
            reports.append(report.__dict__)
    return {"imported": len(reports), "dry_run": payload.dry_run, "reports": reports}


@router.post("/analyst/query")
def analyst_query(payload: AnalystRequest, principal: TeacherOrAdmin, db: DbSession) -> dict:
    """Answer with computed figures. The model explains; it never supplies numbers."""
    indicator_code = _detect_indicator(payload.question)
    country_codes = payload.country_codes or _detect_countries(db, payload.question)
    year_from, year_to = _detect_years(payload.question)

    evidence: dict = {}
    if indicator_code and country_codes:
        evidence = analytics.series(
            db,
            country_codes=country_codes,
            indicator_code=indicator_code,
            year_from=year_from,
            year_to=year_to,
        )
    elif indicator_code:
        evidence = analytics.comparisons(
            db, country_codes=_top_observed(db, indicator_code, limit=5), indicator_code=indicator_code
        )

    facts = []
    for bucket in evidence.get("series", [])[:5]:
        for point in bucket["points"][-3:]:
            facts.append(
                f"{bucket['country_name']} {point['year']}: {point['value']} "
                f"{evidence.get('indicator', {}).get('unit', '')}"
            )
    for row in evidence.get("rows", [])[:5]:
        facts.append(
            f"{row['country_name']} {row['year']}: {row['value']} "
            f"{evidence.get('indicator', {}).get('unit', '')}"
        )

    if not facts:
        answer = (
            "The supplied datasets do not contain observations for that combination"
            + (f" (indicator: {indicator_code})" if indicator_code else "")
            + ". I will not estimate a figure that is not in the data."
        )
        degraded = False
        provider = None
    else:
        context = "\n".join(f"- {fact}" for fact in facts)
        outcome = Orchestrator(db).run(
            task="tutoring",
            payload={
                "question": payload.question,
                "language": "en",
                "reading_level": "standard",
                "accessibility": {},
                "context": context,
                "excerpts": [context],
            },
            entity_type="education_analyst",
        )
        answer = outcome.data.get("answer") or context
        degraded = outcome.degraded
        provider = outcome.provider

    record = AnalystQuery(
        user_id=principal.user_id,
        school_id=principal.school_id,
        question=payload.question,
        intent="indicator_lookup" if indicator_code else "unknown",
        answer=answer,
        evidence={"indicator": indicator_code, "countries": country_codes, "facts": facts[:20]},
        provider=provider,
        degraded=degraded,
    )
    db.add(record)
    db.flush()

    return {
        "answer": answer,
        "indicator": indicator_code,
        "countries": country_codes,
        "years": [year_from, year_to],
        "evidence": facts[:20],
        "unit": evidence.get("indicator", {}).get("unit") if evidence.get("indicator") else None,
        "degraded": degraded,
        "provider": provider,
        "query_id": str(record.id),
        "note": (
            "Figures above are read from the stored observations. The explanation is generated; "
            "the numbers are not."
        )
        if facts
        else "No matching observations.",
    }


@router.get("/analyst/history")
def analyst_history(
    principal: TeacherOrAdmin, db: DbSession, limit: Annotated[int, Query(ge=1, le=50)] = 20
) -> list[dict]:
    rows = db.scalars(
        select(AnalystQuery)
        .where(AnalystQuery.user_id == principal.user_id)
        .order_by(AnalystQuery.created_at.desc())
        .limit(limit)
    ).all()
    return [
        {
            "id": str(row.id),
            "question": row.question,
            "answer": row.answer,
            "intent": row.intent,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }
        for row in rows
    ]


def _top_observed(db: DbSession, indicator_code: str, limit: int = 5) -> list[str]:
    from app.models.education import CountryCatalog, EducationObservation

    indicator = db.scalar(select(IndicatorCatalog).where(IndicatorCatalog.indicator_code == indicator_code))
    if indicator is None:
        return []
    rows = db.execute(
        select(CountryCatalog.country_code, func.count(EducationObservation.id))
        .join(CountryCatalog, CountryCatalog.id == EducationObservation.entity_id)
        .where(EducationObservation.indicator_id == indicator.id, CountryCatalog.is_country.is_(True))
        .group_by(CountryCatalog.country_code)
        .order_by(func.count(EducationObservation.id).desc())
        .limit(limit)
    ).all()
    return [code for code, _ in rows]
