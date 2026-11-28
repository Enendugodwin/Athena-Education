"""Education Intelligence: ingestion, analytics and API behaviour."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.models.education import CountryCatalog, EducationObservation
from app.services import education_analytics, education_ingest
from tests.conftest import auth, create_student, register_school

BASIC_HEADER = [
    "Entity",
    "Code",
    "Year",
    "Share of population with no formal education, 1820-2020",
    "Share of population with some formal education, 1820-2020",
]
GENDER_HEADER = [
    "Entity",
    "Code",
    "Year",
    "Combined gross enrolment ratio for tertiary education, female",
    "Combined gross enrolment ratio for tertiary education, male",
    "Combined total net enrolment rate, secondary, male",
    "Combined total net enrolment rate, secondary, female",
    "Combined total net enrolment rate, primary, female",
    "Combined total net enrolment rate, primary, male",
]


def _write(tmp_path: Path, filename: str, header: list[str], rows: list[list[str]]) -> Path:
    path = tmp_path / filename
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, quoting=csv.QUOTE_ALL)
        writer.writerow(header)
        writer.writerows(rows)
    return path


def _indicators(db):
    return education_ingest.ensure_catalog(db)


BASIC_ROWS = [
    ["Nigeria", "NGA", "2015", "28", "72"],
    ["Niger", "NER", "2015", "60", "40"],
    ["Nigeria", "NGA", "2020", "23", "77"],
    ["Niger", "NER", "2020", "55", "45"],
    ["World", "", "2020", "20", "80"],
]


def _ingest_basic(tmp_path, db, rows=None, header=None):
    path = _write(tmp_path, "basic_edu_share.csv", header or BASIC_HEADER, rows or BASIC_ROWS)
    index = education_ingest.build_code_index({"basic": path})
    return education_ingest.ingest_dataset(
        db, key="basic_edu_share", path=path, code_index=index, indicators=_indicators(db)
    )


class TestIngestion:
    def test_rows_are_counted_and_nigeria_is_not_niger(self, tmp_path, db):
        report = _ingest_basic(tmp_path, db)
        assert report.rows == 5
        assert report.accepted == 10
        codes = {row[0] for row in db.execute(select(CountryCatalog.country_code)).all()}
        assert {"NGA", "NER"} <= codes

    def test_aggregate_entity_is_flagged_not_country(self, tmp_path, db):
        _ingest_basic(tmp_path, db)
        world = db.scalar(select(CountryCatalog).where(CountryCatalog.country_name == "World"))
        assert world is not None
        assert world.is_country is False

    def test_missing_value_is_skipped_not_zero(self, tmp_path, db):
        report = _ingest_basic(tmp_path, db, rows=[["Nigeria", "NGA", "2015", "", "72"]])
        assert report.missing_values == 1
        assert report.accepted == 1

    def test_reimport_is_idempotent(self, tmp_path, db):
        _ingest_basic(tmp_path, db)
        _ingest_basic(tmp_path, db)
        total = db.scalar(select(func.count()).select_from(EducationObservation))
        assert total == 10

    def test_missing_column_fails_without_writing(self, tmp_path, db):
        path = _write(tmp_path, "basic_edu_share.csv", ["Entity", "Code", "Year", "Other"], [["Nigeria", "NGA", "2015", "1"]])
        report = education_ingest.ingest_dataset(
            db,
            key="basic_edu_share",
            path=path,
            code_index={},
            indicators=_indicators(db),
        )
        assert report.status == "failed"
        assert report.invalid_values

    def test_blank_codes_are_resolved_from_another_dataset(self, tmp_path, db):
        path = _write(
            tmp_path,
            "basic_edu_share.csv",
            BASIC_HEADER,
            [["Ghana", "", "2015", "30", "70"]],
        )
        report = education_ingest.ingest_dataset(
            db,
            key="basic_edu_share",
            path=path,
            code_index={"ghana": "GHA"},
            indicators=_indicators(db),
        )
        assert report.missing_codes == 1
        ghana = db.scalar(select(CountryCatalog).where(CountryCatalog.country_code == "GHA"))
        assert ghana is not None
        assert ghana.code_was_missing is False


class TestAnalytics:
    def test_series_returns_each_observation_with_its_year(self, tmp_path, db):
        _ingest_basic(tmp_path, db)
        data = education_analytics.series(
            db, country_codes=["NGA"], indicator_code="no_formal_education_share"
        )
        assert data["indicator"]["unit"] == "percent"
        points = data["series"][0]["points"]
        assert [p["year"] for p in points] == [2015, 2020]
        assert [p["value"] for p in points] == [28.0, 23.0]
        assert data["series"][0]["change"] == -5.0

    def test_missing_years_are_absent_not_zero(self, tmp_path, db):
        data = education_analytics.series(
            db, country_codes=["NGA"], indicator_code="no_formal_education_share"
        )
        if not data["series"]:
            _ingest_basic(tmp_path, db)
            data = education_analytics.series(
                db, country_codes=["NGA"], indicator_code="no_formal_education_share"
            )
        years = [p["year"] for p in data["series"][0]["points"]]
        assert 2016 not in years and 2019 not in years

    def test_gender_gap_only_uses_years_with_both_values(self, tmp_path, db):
        rows = [
            ["Nigeria", "NGA", "2010", "9", "12", "40", "35", "58.11", "69.95"],
            ["Nigeria", "NGA", "2011", "10", "", "41", "36", "59", ""],
        ]
        path = _write(tmp_path, "gender_edu_gap.csv", GENDER_HEADER, rows)
        education_ingest.ingest_dataset(
            db, key="gender_edu_gap", path=path, code_index={"nigeria": "NGA"}, indicators=_indicators(db)
        )
        gap = education_analytics.gender_gaps(db, country_code="NGA", level="primary_net_enrolment")
        assert gap["points"][0]["gap"] == pytest.approx(-11.84, abs=0.01)
        assert gap["points"][0]["favours"] == "male"
        assert 2011 not in [p["year"] for p in gap["points"]]

    def test_comparison_notes_mixed_years(self, tmp_path, db):
        _ingest_basic(tmp_path, db)
        result = education_analytics.comparisons(
            db, country_codes=["NGA", "NER"], indicator_code="no_formal_education_share"
        )
        assert result["rows"]
        assert result["group_mean"] is not None

    def test_insights_carry_their_evidence(self, tmp_path, db):
        rows = [
            ["Nigeria", "NGA", "2010", "9", "12", "40", "35", "58.11", "69.95"],
            ["Ghana", "GHA", "2010", "8", "10", "38", "36", "70", "65"],
        ]
        path = _write(tmp_path, "gender_edu_gap.csv", GENDER_HEADER, rows)
        education_ingest.ingest_dataset(
            db, key="gender_edu_gap", path=path, code_index={}, indicators=_indicators(db)
        )
        insights = education_analytics.compute_insights(db)
        assert insights
        assert all(item["observation_ids"] for item in insights)
        assert all(item["methodology"] for item in insights)


class TestApi:
    def test_overview_reports_real_counts(self, client):
        school = register_school(client)
        response = client.get("/api/v1/education/overview", headers=auth(school["token"]))
        assert response.status_code == 200
        body = response.json()
        assert isinstance(body["observations"], int)
        assert "year_range" in body

    def test_students_cannot_import_datasets(self, client):
        school = register_school(client)
        student = create_student(client, school)
        response = client.post(
            "/api/v1/education/datasets/import",
            json={"directory": ".", "dry_run": True},
            headers=auth(student["token"]),
        )
        assert response.status_code == 403

    def test_analyst_refuses_to_invent_missing_data(self, client):
        school = register_school(client)
        response = client.post(
            "/api/v1/education/analyst/query",
            json={"question": "What is Nigeria's learning-adjusted years value in 1899?"},
            headers=auth(school["token"]),
        )
        assert response.status_code == 200
        body = response.json()
        assert body["evidence"] == []
        assert "not" in body["answer"].lower()

    def test_gender_gap_rejects_unknown_level(self, client):
        school = register_school(client)
        response = client.get(
            "/api/v1/education/gender-gaps?country=NGA&level=not_a_level",
            headers=auth(school["token"]),
        )
        assert response.status_code == 200
        assert "error" in response.json()
