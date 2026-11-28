"""Education analytics: trends, comparisons, gender gaps and deterministic insights.

All numbers are computed in SQL/Python from stored observations. The AI analyst may
explain these results but never produces them.
"""

from __future__ import annotations

import uuid
from statistics import mean

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.models.education import (
    CountryCatalog,
    DatasetRegistry,
    EducationObservation,
    IndicatorCatalog,
    IndicatorInsight,
)

GENDER_PAIRS = {
    "primary_net_enrolment": (
        "primary_net_enrolment_female",
        "primary_net_enrolment_male",
        "Primary net enrolment",
    ),
    "secondary_net_enrolment": (
        "secondary_net_enrolment_female",
        "secondary_net_enrolment_male",
        "Secondary net enrolment",
    ),
    "tertiary_gross_enrolment": (
        "tertiary_gross_enrolment_female",
        "tertiary_gross_enrolment_male",
        "Tertiary gross enrolment",
    ),
}


def overview(db: Session) -> dict:
    datasets = db.scalar(select(func.count()).select_from(DatasetRegistry)) or 0
    observations = db.scalar(select(func.count()).select_from(EducationObservation)) or 0
    entities = db.scalar(select(func.count()).select_from(CountryCatalog)) or 0
    countries = (
        db.scalar(
            select(func.count()).select_from(CountryCatalog).where(CountryCatalog.is_country.is_(True))
        )
        or 0
    )
    indicators = db.scalar(select(func.count()).select_from(IndicatorCatalog)) or 0
    first_year, last_year = db.execute(
        select(func.min(EducationObservation.year), func.max(EducationObservation.year))
    ).one()
    last_import = db.scalar(select(func.max(DatasetRegistry.imported_at)))

    latest_by_indicator = []
    rows = db.execute(
        select(
            IndicatorCatalog.indicator_code,
            IndicatorCatalog.indicator_name,
            IndicatorCatalog.unit,
            func.max(EducationObservation.year),
            func.count(EducationObservation.id),
        )
        .join(EducationObservation, EducationObservation.indicator_id == IndicatorCatalog.id)
        .group_by(IndicatorCatalog.id)
        .order_by(IndicatorCatalog.category, IndicatorCatalog.indicator_code)
    ).all()
    for code, name, unit, latest, count in rows:
        latest_by_indicator.append(
            {"indicator_code": code, "name": name, "unit": unit, "latest_year": latest, "observations": count}
        )

    return {
        "datasets": int(datasets),
        "observations": int(observations),
        "entities": int(entities),
        "countries": int(countries),
        "indicators": int(indicators),
        "year_range": [int(first_year) if first_year else None, int(last_year) if last_year else None],
        "last_import": last_import.isoformat() if last_import else None,
        "indicators_detail": latest_by_indicator,
    }


def list_indicator_rows(db: Session) -> list[dict]:
    rows = db.execute(
        select(
            IndicatorCatalog,
            func.count(EducationObservation.id),
            func.min(EducationObservation.year),
            func.max(EducationObservation.year),
        )
        .outerjoin(EducationObservation, EducationObservation.indicator_id == IndicatorCatalog.id)
        .group_by(IndicatorCatalog.id)
        .order_by(IndicatorCatalog.category, IndicatorCatalog.indicator_code)
    ).all()
    return [
        {
            "indicator_code": ind.indicator_code,
            "indicator_name": ind.indicator_name,
            "description": ind.description,
            "category": ind.category,
            "unit": ind.unit,
            "measurement_type": ind.measurement_type,
            "sex_disaggregation": ind.sex_disaggregation,
            "observations": int(count),
            "first_year": first,
            "last_year": last,
        }
        for ind, count, first, last in rows
    ]


def search_countries(db: Session, *, query: str | None = None, only_countries: bool = True, limit: int = 300) -> list[dict]:
    stmt = select(CountryCatalog)
    if only_countries:
        stmt = stmt.where(CountryCatalog.is_country.is_(True))
    if query:
        stmt = stmt.where(CountryCatalog.standardized_name.ilike(f"%{query}%"))
    rows = db.scalars(stmt.order_by(CountryCatalog.standardized_name).limit(limit)).all()
    return [
        {
            "country_code": row.country_code,
            "country_name": row.country_name,
            "is_country": row.is_country,
            "code_was_missing": row.code_was_missing,
        }
        for row in rows
    ]


def resolve_entity_codes(db: Session, codes: list[str]) -> list[CountryCatalog]:
    if not codes:
        return []
    return list(
        db.scalars(select(CountryCatalog).where(CountryCatalog.country_code.in_([c.upper() for c in codes]))).all()
    )


def series(
    db: Session,
    *,
    country_codes: list[str],
    indicator_code: str,
    year_from: int | None = None,
    year_to: int | None = None,
) -> dict:
    indicator = db.scalar(select(IndicatorCatalog).where(IndicatorCatalog.indicator_code == indicator_code))
    if indicator is None:
        return {"indicator": None, "series": [], "note": "Unknown indicator."}

    entities = resolve_entity_codes(db, country_codes)
    if not entities:
        return {"indicator": indicator_code, "series": [], "note": "No matching country/entity."}

    stmt = (
        select(EducationObservation, CountryCatalog)
        .join(CountryCatalog, CountryCatalog.id == EducationObservation.entity_id)
        .where(
            EducationObservation.indicator_id == indicator.id,
            EducationObservation.entity_id.in_([e.id for e in entities]),
        )
        .order_by(CountryCatalog.standardized_name, EducationObservation.year)
    )
    if year_from:
        stmt = stmt.where(EducationObservation.year >= year_from)
    if year_to:
        stmt = stmt.where(EducationObservation.year <= year_to)

    buckets: dict[str, dict] = {}
    for observation, entity in db.execute(stmt).all():
        bucket = buckets.setdefault(
            entity.country_code,
            {
                "country_code": entity.country_code,
                "country_name": entity.country_name,
                "points": [],
            },
        )
        bucket["points"].append(
            {
                "year": observation.year,
                "value": observation.value,
                "observation_id": str(observation.id),
                "quality": observation.quality_status,
            }
        )

    for bucket in buckets.values():
        values = [p["value"] for p in bucket["points"]]
        bucket["latest"] = bucket["points"][-1] if bucket["points"] else None
        bucket["change"] = round(values[-1] - values[0], 4) if len(values) >= 2 else None
        bucket["years_observed"] = len(values)

    return {
        "indicator": {
            "indicator_code": indicator.indicator_code,
            "indicator_name": indicator.indicator_name,
            "unit": indicator.unit,
            "measurement_type": indicator.measurement_type,
            "category": indicator.category,
            "description": indicator.description,
        },
        "series": list(buckets.values()),
        "note": "Missing years are absent, not zero.",
    }


def comparisons(db: Session, *, country_codes: list[str], indicator_code: str, year: int | None = None) -> dict:
    data = series(db, country_codes=country_codes, indicator_code=indicator_code)
    if not data.get("indicator"):
        return data

    rows = []
    for bucket in data["series"]:
        points = bucket["points"]
        if not points:
            continue
        point = next((p for p in points if p["year"] == year), points[-1]) if year else points[-1]
        rows.append(
            {
                "country_code": bucket["country_code"],
                "country_name": bucket["country_name"],
                "year": point["year"],
                "value": point["value"],
                "observation_id": point["observation_id"],
            }
        )

    values = [r["value"] for r in rows]
    group_mean = mean(values) if values else None
    for row in rows:
        row["difference_from_mean"] = round(row["value"] - group_mean, 4) if group_mean is not None else None

    years = {r["year"] for r in rows}
    note = None
    if len(years) > 1:
        note = (
            "These values come from different years ("
            + ", ".join(str(y) for y in sorted(years))
            + "); compare with that in mind."
        )
    elif not rows:
        note = "No observations for this selection."

    return {
        "indicator": data["indicator"],
        "unit": data["indicator"]["unit"],
        "rows": sorted(rows, key=lambda r: r["value"], reverse=True),
        "group_mean": round(group_mean, 4) if group_mean is not None else None,
        "note": note,
    }


def gender_gaps(
    db: Session,
    *,
    country_code: str,
    level: str = "primary_net_enrolment",
    year_from: int | None = None,
) -> dict:
    pair = GENDER_PAIRS.get(level)
    if pair is None:
        return {"error": "Unknown level", "available": list(GENDER_PAIRS)}

    female_code, male_code, label = pair
    entity = db.scalar(select(CountryCatalog).where(CountryCatalog.country_code == country_code.upper()))
    if entity is None:
        return {"error": f"No entity {country_code}", "available": list(GENDER_PAIRS)}

    def fetch(code: str) -> dict[int, tuple[float, str]]:
        indicator = db.scalar(select(IndicatorCatalog).where(IndicatorCatalog.indicator_code == code))
        if indicator is None:
            return {}
        stmt = select(EducationObservation).where(
            EducationObservation.entity_id == entity.id,
            EducationObservation.indicator_id == indicator.id,
        )
        if year_from:
            stmt = stmt.where(EducationObservation.year >= year_from)
        return {o.year: (o.value, str(o.id)) for o in db.scalars(stmt.order_by(EducationObservation.year)).all()}

    females, males = fetch(female_code), fetch(male_code)
    indicator = db.scalar(select(IndicatorCatalog).where(IndicatorCatalog.indicator_code == female_code))

    points = []
    for year in sorted(set(females) & set(males)):
        female_value = females[year][0]
        male_value = males[year][0]
        gap = round(female_value - male_value, 4)
        points.append(
            {
                "year": year,
                "female": female_value,
                "male": male_value,
                "gap": gap,
                "favours": "female" if gap > 0 else ("male" if gap < 0 else "equal"),
                "observation_ids": [females[year][1], males[year][1]],
            }
        )

    latest = points[-1] if points else None
    return {
        "country": {"country_code": entity.country_code, "country_name": entity.country_name},
        "level": level,
        "label": label,
        "unit": indicator.unit if indicator else None,
        "measurement_type": indicator.measurement_type if indicator else None,
        "definition": "Gender Gap = female value − male value, in the indicator's own unit.",
        "caveat": (
            "A gap shows a difference in the indicator, not a verdict on gender equality. "
            "Gross enrolment ratios can exceed 100 and are not attendance rates."
        ),
        "points": points,
        "latest": latest,
    }


def compute_insights(db: Session, *, limit: int = 20) -> list[dict]:
    """Rebuild deterministic insights. Each carries the observations that produced it."""
    db.query(IndicatorInsight).delete()
    found: list[IndicatorInsight] = []

    for level, (female_code, male_code, label) in GENDER_PAIRS.items():
        female = db.scalar(select(IndicatorCatalog).where(IndicatorCatalog.indicator_code == female_code))
        male = db.scalar(select(IndicatorCatalog).where(IndicatorCatalog.indicator_code == male_code))
        if not female or not male:
            continue

        latest_year = db.scalar(
            select(func.max(EducationObservation.year)).where(
                EducationObservation.indicator_id.in_([female.id, male.id])
            )
        )
        if latest_year is None:
            continue

        rows = db.execute(
            select(CountryCatalog, EducationObservation)
            .join(EducationObservation, EducationObservation.entity_id == CountryCatalog.id)
            .where(
                EducationObservation.indicator_id.in_([female.id, male.id]),
                EducationObservation.year == latest_year,
                CountryCatalog.is_country.is_(True),
            )
        ).all()

        per_country: dict[uuid.UUID, dict] = {}
        for entity, observation in rows:
            entry = per_country.setdefault(
                entity.id, {"entity": entity, "female": None, "male": None, "ids": []}
            )
            if observation.indicator_id == female.id:
                entry["female"] = observation.value
                entry["ids"].append(str(observation.id))
            else:
                entry["male"] = observation.value
                entry["ids"].append(str(observation.id))

        gaps = [
            {
                "entity": entry["entity"],
                "gap": round(entry["female"] - entry["male"], 4),
                "ids": entry["ids"],
            }
            for entry in per_country.values()
            if entry["female"] is not None and entry["male"] is not None
        ]
        if not gaps:
            continue

        gaps.sort(key=lambda item: item["gap"])
        for descriptor, pick in (("largest female disadvantage", gaps[0]), ("largest female advantage", gaps[-1])):
            found.append(
                IndicatorInsight(
                    insight_type="gender_gap_extreme",
                    title=f"{pick['entity'].country_name}: {descriptor} in {label.lower()} ({latest_year})",
                    description=(
                        f"{pick['entity'].country_name} shows {label.lower()} of {pick['gap']:+.2f} "
                        f"percentage points of the female–male difference in {latest_year}. "
                        "This is a difference in the indicator, not a judgement about gender equality."
                    ),
                    indicator_id=female.id,
                    entity_ids=[str(pick["entity"].id)],
                    observation_ids=pick["ids"],
                    years=[latest_year],
                    methodology="female value − male value, same indicator, same year, countries only",
                    confidence="high",
                    magnitude=pick["gap"],
                )
            )

    # Steepest recent movement in learning-adjusted years.
    lay = db.scalar(select(IndicatorCatalog).where(IndicatorCatalog.indicator_code == "learning_adjusted_years"))
    if lay is not None:
        rows = db.execute(
            select(CountryCatalog, EducationObservation)
            .join(EducationObservation, EducationObservation.entity_id == CountryCatalog.id)
            .where(EducationObservation.indicator_id == lay.id, CountryCatalog.is_country.is_(True))
            .order_by(CountryCatalog.standardized_name, EducationObservation.year)
        ).all()
        grouped: dict[uuid.UUID, list] = {}
        for entity, observation in rows:
            grouped.setdefault(entity.id, []).append((observation, entity))
        movements = []
        for entries in grouped.values():
            if len(entries) < 2:
                continue
            first_obs, entity = entries[0]
            last_obs, _ = entries[-1]
            movements.append(
                {
                    "entity": entity,
                    "delta": round(last_obs.value - first_obs.value, 3),
                    "from": first_obs.year,
                    "to": last_obs.year,
                    "ids": [str(first_obs.id), str(last_obs.id)],
                }
            )
        if movements:
            movements.sort(key=lambda item: item["delta"])
            for descriptor, pick in (("largest decline", movements[0]), ("largest improvement", movements[-1])):
                found.append(
                    IndicatorInsight(
                        insight_type="learning_outcome_movement",
                        title=f"{pick['entity'].country_name}: {descriptor} in learning-adjusted years",
                        description=(
                            f"Between {pick['from']} and {pick['to']}, learning-adjusted years of "
                            f"schooling in {pick['entity'].country_name} moved {pick['delta']:+.2f} years."
                        ),
                        indicator_id=lay.id,
                        entity_ids=[str(pick["entity"].id)],
                        observation_ids=pick["ids"],
                        years=[pick["from"], pick["to"]],
                        methodology="last observed value − first observed value, per country",
                        confidence="high" if pick["to"] - pick["from"] >= 3 else "medium",
                        magnitude=pick["delta"],
                    )
                )

    for insight in found[:limit]:
        db.add(insight)
    db.flush()

    return [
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
        for i in found[:limit]
    ]


def dataset_quality(db: Session) -> list[dict]:
    rows = db.scalars(select(DatasetRegistry).order_by(DatasetRegistry.dataset_name)).all()
    return [
        {
            "dataset_name": row.dataset_name,
            "original_filename": row.original_filename,
            "checksum": row.checksum,
            "record_count": row.record_count,
            "accepted_count": row.accepted_count,
            "rejected_count": row.rejected_count,
            "missing_value_count": row.missing_value_count,
            "duplicate_count": row.duplicate_count,
            "import_status": row.import_status,
            "imported_at": row.imported_at.isoformat() if row.imported_at else None,
            "licence": row.licence,
            "quality_report": row.quality_report,
        }
        for row in rows
    ]
