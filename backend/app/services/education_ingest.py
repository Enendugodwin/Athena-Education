"""Ingestion of the organizer CSVs into education observations.

Design rules, all enforced here:

* the source files are read, never written;
* a blank cell is skipped, never stored as zero;
* re-running an import updates rather than duplicates (unique entity/indicator/year);
* a country code is filled from another dataset's row for the same entity name, and
  when that fails the entity is kept but flagged, never guessed;
* Niger and Nigeria are distinct codes (NER / NGA) and are never conflated.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.education import (
    CountryCatalog,
    DatasetRegistry,
    EducationObservation,
    IndicatorCatalog,
)

# Entity names that are aggregates, not countries.
AGGREGATE_NAMES = {
    "world",
    "africa",
    "asia",
    "europe",
    "north america",
    "south america",
    "oceania",
    "sub-saharan africa",
    "latin america and the caribbean",
    "europe and central asia",
    "east asia and pacific",
    "middle east and north africa",
    "south asia",
    "high-income countries",
    "low-income countries",
    "lower-middle-income countries",
    "upper-middle-income countries",
    "oecd countries",
    "european union",
}

# indicator_code -> (name, category, unit, measurement_type, sex, source column, description)
INDICATORS: dict[str, dict[str, str]] = {
    "no_formal_education_share": {
        "name": "Population with no formal education",
        "category": "participation",
        "unit": "percent",
        "measurement_type": "population_share",
        "sex": "total",
        "source_column": "Share of population with no formal education, 1820-2020",
        "description": (
            "Share of the population that received no formal education. A population-level "
            "indicator, not the proportion of current schoolchildren out of school."
        ),
    },
    "some_formal_education_share": {
        "name": "Population with some formal education",
        "category": "participation",
        "unit": "percent",
        "measurement_type": "population_share",
        "sex": "total",
        "source_column": "Share of population with some formal education, 1820-2020",
        "description": "Share of the population with any formal education.",
    },
    "tertiary_gross_enrolment_female": {
        "name": "Tertiary gross enrolment ratio, female",
        "category": "gender",
        "unit": "ratio",
        "measurement_type": "gross_enrolment_ratio",
        "sex": "female",
        "source_column": "Combined gross enrolment ratio for tertiary education, female",
        "description": (
            "Gross enrolment counts all enrolled students regardless of age, so it can exceed "
            "100 and is not an attendance percentage."
        ),
    },
    "tertiary_gross_enrolment_male": {
        "name": "Tertiary gross enrolment ratio, male",
        "category": "gender",
        "unit": "ratio",
        "measurement_type": "gross_enrolment_ratio",
        "sex": "male",
        "source_column": "Combined gross enrolment ratio for tertiary education, male",
        "description": "See the female series; both are gross ratios with the same caveat.",
    },
    "secondary_net_enrolment_female": {
        "name": "Secondary net enrolment rate, female",
        "category": "gender",
        "unit": "percent",
        "measurement_type": "net_enrolment_rate",
        "sex": "female",
        "source_column": "Combined total net enrolment rate, secondary, female",
        "description": "Net rate counts only pupils of official secondary school age.",
    },
    "secondary_net_enrolment_male": {
        "name": "Secondary net enrolment rate, male",
        "category": "gender",
        "unit": "percent",
        "measurement_type": "net_enrolment_rate",
        "sex": "male",
        "source_column": "Combined total net enrolment rate, secondary, male",
        "description": "See the female series.",
    },
    "primary_net_enrolment_female": {
        "name": "Primary net enrolment rate, female",
        "category": "gender",
        "unit": "percent",
        "measurement_type": "net_enrolment_rate",
        "sex": "female",
        "source_column": "Combined total net enrolment rate, primary, female",
        "description": "Net rate counts only pupils of official primary school age.",
    },
    "primary_net_enrolment_male": {
        "name": "Primary net enrolment rate, male",
        "category": "gender",
        "unit": "percent",
        "measurement_type": "net_enrolment_rate",
        "sex": "male",
        "source_column": "Combined total net enrolment rate, primary, male",
        "description": "See the female series.",
    },
    "learning_adjusted_years": {
        "name": "Learning-adjusted years of school",
        "category": "learning",
        "unit": "years",
        "measurement_type": "learning_adjusted_years",
        "sex": "total",
        "source_column": "Learning-Adjusted Years of School",
        "description": (
            "Years of schooling adjusted for how much children actually learn. A national "
            "measure, not an individual learner's attainment."
        ),
    },
    "out_of_school_male": {
        "name": "Out-of-school children, adolescents and youth, male",
        "category": "exclusion",
        "unit": "persons",
        "measurement_type": "population_count",
        "sex": "male",
        "source_column": (
            "Out-of-school children, adolescents and youth of primary and secondary school age, "
            "male (number)"
        ),
        "description": "Absolute number of out-of-school males of primary and secondary age.",
    },
    "out_of_school_female": {
        "name": "Out-of-school children, adolescents and youth, female",
        "category": "exclusion",
        "unit": "persons",
        "measurement_type": "population_count",
        "sex": "female",
        "source_column": (
            "Out-of-school children, adolescents and youth of primary and secondary school age, "
            "female (number)"
        ),
        "description": "Absolute number of out-of-school females of primary and secondary age.",
    },
}

DATASETS: dict[str, dict] = {
    "basic_edu_share": {
        "file": "basic_edu_share.csv",
        "columns": {
            "Share of population with no formal education, 1820-2020": "no_formal_education_share",
            "Share of population with some formal education, 1820-2020": "some_formal_education_share",
        },
        "description": "Formal education participation, 1820-2020.",
    },
    "gender_edu_gap": {
        "file": "gender_edu_gap.csv",
        "columns": {
            "Combined gross enrolment ratio for tertiary education, female": "tertiary_gross_enrolment_female",
            "Combined gross enrolment ratio for tertiary education, male": "tertiary_gross_enrolment_male",
            "Combined total net enrolment rate, secondary, female": "secondary_net_enrolment_female",
            "Combined total net enrolment rate, secondary, male": "secondary_net_enrolment_male",
            "Combined total net enrolment rate, primary, female": "primary_net_enrolment_female",
            "Combined total net enrolment rate, primary, male": "primary_net_enrolment_male",
        },
        "description": "Gender-disaggregated enrolment indicators.",
    },
    "learning_adjusted_years": {
        "file": "learning_adjusted_years.csv",
        "columns": {"Learning-Adjusted Years of School": "learning_adjusted_years"},
        "description": "Learning-adjusted years of schooling.",
    },
    "out_of_school_children": {
        "file": "out_of_school_children.csv",
        "columns": {
            "Out-of-school children, adolescents and youth of primary and secondary school age, male (number)": "out_of_school_male",
            "Out-of-school children, adolescents and youth of primary and secondary school age, female (number)": "out_of_school_female",
        },
        "description": "Out-of-school children by sex.",
    },
}

CODE_RE = re.compile(r"^[A-Z]{3}$")


def _flush(db: Session, rows: list[dict]) -> None:
    """One statement per batch instead of one per observation."""
    from sqlalchemy.dialects.postgresql import insert as pg_insert

    statement = pg_insert(EducationObservation).values(rows)
    db.execute(
        statement.on_conflict_do_update(
            constraint="uq_observation_point",
            set_={
                "value": statement.excluded.value,
                "unit": statement.excluded.unit,
                "source_dataset_id": statement.excluded.source_dataset_id,
                "original_value": statement.excluded.original_value,
                "quality_status": statement.excluded.quality_status,
            },
        )
    )
    db.flush()


@dataclass
class DatasetReport:
    dataset: str
    filename: str
    checksum: str
    rows: int = 0
    accepted: int = 0
    rejected: int = 0
    missing_values: int = 0
    duplicates: int = 0
    missing_codes: int = 0
    unresolved_entities: list[str] = field(default_factory=list)
    invalid_values: list[str] = field(default_factory=list)
    status: str = "succeeded"


def _decode(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("file is not readable as text")


def _to_float(value: str) -> float | None:
    text = (value or "").strip().replace(",", "")
    if not text or text.lower() in {"na", "n/a", "null", "none", "..", "-"}:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _standardise(name: str) -> str:
    return re.sub(r"\s+", " ", name).strip()


def _slug_code(name: str) -> str:
    return ("X-" + re.sub(r"[^A-Z0-9]+", "-", name.upper()).strip("-"))[:16]


def ensure_catalog(db: Session) -> dict[str, IndicatorCatalog]:
    existing = {row.indicator_code: row for row in db.scalars(select(IndicatorCatalog)).all()}
    for code, spec in INDICATORS.items():
        if code in existing:
            continue
        row = IndicatorCatalog(
            indicator_code=code,
            indicator_name=spec["name"],
            description=spec["description"],
            category=spec["category"],
            unit=spec["unit"],
            measurement_type=spec["measurement_type"],
            sex_disaggregation=spec["sex"],
            source_column=spec["source_column"],
            definition=spec["description"],
            higher_is_better=spec["category"] not in {"exclusion"},
        )
        db.add(row)
        existing[code] = row
    db.flush()
    return existing


def _entity(db: Session, code: str | None, name: str, cache: dict[str, CountryCatalog]) -> CountryCatalog:
    key = (code or _slug_code(name)).upper()
    if key in cache:
        return cache[key]
    row = db.scalar(select(CountryCatalog).where(CountryCatalog.country_code == key))
    if row is None:
        entity = CountryCatalog(
            country_code=key,
            country_name=_standardise(name),
            standardized_name=_standardise(name),
            is_country=bool(code) and name.strip().lower() not in AGGREGATE_NAMES and bool(CODE_RE.match(key)),
            code_was_missing=not bool(code),
        )
        db.add(entity)
        db.flush()
        row = entity
    cache[key] = row
    return row


def build_code_index(paths: dict[str, Path]) -> dict[str, str]:
    """Learn name -> code from rows that have a code, so blanks can be filled safely."""
    index: dict[str, str] = {}
    for path in paths.values():
        if not path.exists():
            continue
        text = _decode(path.read_bytes())
        for row in csv.DictReader(io.StringIO(text)):
            name = _standardise(row.get("Entity") or "")
            code = (row.get("Code") or "").strip()
            if name and CODE_RE.match(code):
                index.setdefault(name.lower(), code)
    return index


def ingest_dataset(
    db: Session,
    *,
    key: str,
    path: Path,
    code_index: dict[str, str],
    indicators: dict[str, IndicatorCatalog],
    dry_run: bool = False,
) -> DatasetReport:
    spec = DATASETS[key]
    raw = path.read_bytes()
    report = DatasetReport(
        dataset=key,
        filename=path.name,
        checksum=hashlib.sha256(raw).hexdigest(),
    )

    registry = db.scalar(select(DatasetRegistry).where(DatasetRegistry.dataset_name == key))
    if registry is None:
        registry = DatasetRegistry(
            dataset_name=key,
            original_filename=path.name,
            source_organization="Hackathon organiser dataset",
            source_description=spec["description"],
            licence="Not stated in the supplied files. Confirm with the organiser before redistribution.",
            checksum=report.checksum,
            import_status="pending",
        )
        db.add(registry)
        db.flush()

    text = _decode(raw)
    reader = csv.DictReader(io.StringIO(text))
    headers = reader.fieldnames or []
    missing_columns = [column for column in spec["columns"] if column not in headers]
    if missing_columns:
        report.status = "failed"
        report.invalid_values = [f"missing column: {c}" for c in missing_columns]
        registry.import_status = "failed"
        registry.quality_report = {"missing_columns": missing_columns}
        db.flush()
        return report

    cache: dict[str, CountryCatalog] = {}
    seen: set[tuple[str, str, int]] = set()
    pending: list[dict] = []

    for row in reader:
        report.rows += 1
        name = _standardise(row.get("Entity") or "")
        raw_code = (row.get("Code") or "").strip()
        if not name:
            report.rejected += 1
            continue

        code = raw_code if CODE_RE.match(raw_code) else None
        if code is None:
            code = code_index.get(name.lower())
            if code:
                report.missing_codes += 1
            else:
                report.missing_codes += 1
                report.unresolved_entities.append(name)

        year_text = (row.get("Year") or "").strip()
        try:
            year = int(float(year_text))
        except ValueError:
            report.rejected += 1
            report.invalid_values.append(f"{name}: bad year {year_text!r}")
            continue

        entity = _entity(db, code, name, cache)

        for column, indicator_code in spec["columns"].items():
            cell = row.get(column)
            if cell is None or not str(cell).strip():
                report.missing_values += 1
                continue
            value = _to_float(cell)
            if value is None:
                report.missing_values += 1
                report.invalid_values.append(f"{name} {year} {indicator_code}: {cell!r}")
                continue

            fingerprint = (str(entity.id), indicator_code, year)
            if fingerprint in seen:
                report.duplicates += 1
                continue
            seen.add(fingerprint)

            indicator = indicators[indicator_code]
            quality = "ok" if code and not entity.code_was_missing else "derived_code"
            pending.append(
                {
                    "entity_id": entity.id,
                    "indicator_id": indicator.id,
                    "year": year,
                    "value": value,
                    "unit": indicator.unit,
                    "source_dataset_id": registry.id,
                    "original_value": str(cell)[:64],
                    "quality_status": quality,
                }
            )
            report.accepted += 1
            if len(pending) >= 500:
                _flush(db, pending)
                pending = []

    if pending:
        _flush(db, pending)
        pending = []

    registry.original_filename = path.name
    registry.checksum = report.checksum
    registry.record_count = report.rows
    registry.accepted_count = report.accepted
    registry.rejected_count = report.rejected
    registry.missing_value_count = report.missing_values
    registry.duplicate_count = report.duplicates
    registry.import_status = report.status
    registry.imported_at = datetime.now(UTC)
    registry.quality_report = {
        "missing_codes": report.missing_codes,
        "unresolved_entities": sorted(set(report.unresolved_entities))[:50],
        "invalid_values": report.invalid_values[:50],
        "columns": list(spec["columns"]),
    }

    if dry_run:
        db.rollback()
    else:
        db.flush()
    return report
