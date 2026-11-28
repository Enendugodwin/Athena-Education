# Education Intelligence

Aggregate national education indicators, imported from the four organizer CSV
files, exposed through Athena's existing API, auth and design system.

This is **not** learner data. Nothing here describes an individual student, and
these datasets are never used to train a model or to predict a learner's
performance.

> One consolidated document instead of seven separate files, so the material stays
> in one place. The sections below cover architecture, the data dictionary,
> ingestion, the API, the AI analyst, data quality and security.

---

## 1. Architecture

```
CSV files (organizer)
   │  python -m app.scripts.import_education_datasets
   ▼
app/services/education_ingest.py   normalize + validate + idempotent upsert
   ▼
PostgreSQL (Neon):  dataset_registry · country_catalog · indicator_catalog
                    education_observations · indicator_insights · analyst_queries
   ▼
app/services/education_analytics.py   trends · comparisons · gender gaps · insights
   ▼
/api/v1/education/*   →   /education (Next.js dashboard)
```

Deliberate decisions:

- **Separate tables, no tenant scoping.** The same indicator series is valid for
  every school, so these rows carry no `school_id` and no RLS policy. They are
  aggregate statistics, not school-owned records.
- **Analytics in Python/SQL, never in the model.** Every number returned to a user
  is computed from stored observations.
- **Two roles, as elsewhere.** Imports run as the schema owner; the API reads as
  `athena_app`.

## 2. Data dictionary

### Indicators

| Code | Unit | Measurement | Meaning |
|---|---|---|---|
| `no_formal_education_share` | percent | population share | Share of the population with no formal education |
| `some_formal_education_share` | percent | population share | Share with any formal education |
| `primary_net_enrolment_female` / `_male` | percent | net enrolment rate | Pupils of official primary age enrolled |
| `secondary_net_enrolment_female` / `_male` | percent | net enrolment rate | Pupils of official secondary age enrolled |
| `tertiary_gross_enrolment_female` / `_male` | ratio | gross enrolment ratio | All tertiary students; **can exceed 100**, not attendance |
| `learning_adjusted_years` | years | learning-adjusted years | Years of school adjusted for actual learning |
| `out_of_school_male` / `_female` | persons | population count | Out-of-school children, adolescents and youth |

Gross ratios and net rates are never compared with each other, and a count is
never presented alongside a percentage as if they shared a unit.

### Entities

`country_catalog` stores countries, territories and aggregates. Aggregates
(`World`, `Sub-Saharan Africa`, …) are kept but `is_country = false`, so a filter
on countries never silently includes `World`. Rows whose source `Code` was blank
are resolved by matching the entity name against a row that *does* carry a code in
any of the four files; if that fails, the entity is kept with a synthetic code
(`X-…`) and `code_was_missing = true`. Nothing is guessed.

**Niger (NER) and Nigeria (NGA) are distinct rows.** The out-of-school dataset has
no Nigeria entry; the UI and analyst therefore report Nigeria as unavailable
rather than borrowing Niger's figures.

## 3. Ingestion

```bash
python -m app.scripts.import_education_datasets \
  --directory "C:/Users/user/Downloads/Education dataset"

# options
--dataset gender_edu_gap     # one file
--dry-run                    # validate, write nothing
```

Steps: discover → read UTF-8 (BOM-tolerant, latin-1 fallback) → verify every
expected column exists → normalise entity names → resolve codes → parse years →
parse values (blank/`na`/`..` skipped) → detect duplicates → bulk upsert in batches
of 500 → record a provenance row.

Rules:

- **Blank is skipped, never zero.** 12,086 blank cells across the four files stayed
  blank; none became `0`.
- **Idempotent.** The unique key is `(entity_id, indicator_id, year)` and batches
  use `ON CONFLICT DO UPDATE`, so re-running updates in place.
- **Source files are only read.** The checksum recorded is of the file as supplied.
- **Failure is loud.** A missing column marks the dataset `failed` and writes
  nothing.

Recorded per dataset in `dataset_registry`: filename, SHA-256, rows, accepted,
rejected, missing values, duplicates, missing codes, status, timestamp, and a JSON
quality report.

## 4. API

| Method | Path | Who |
|---|---|---|
| GET | `/education/overview` | teacher, admin |
| GET | `/education/indicators` | any signed-in user |
| GET | `/education/indicators/{code}` | any signed-in user |
| GET | `/education/countries?q=&only_countries=` | any signed-in user |
| GET | `/education/trends?indicator=&country=&year_from=&year_to=` | teacher, admin |
| GET | `/education/comparisons?indicator=&country=…&year=` | teacher, admin (max 5 countries) |
| GET | `/education/gender-gaps?country=&level=&year_from=` | teacher, admin |
| GET | `/education/insights?refresh=` | teacher, admin |
| GET | `/education/datasets` | any signed-in user |
| GET | `/education/datasets/{name}/quality-report` | any signed-in user |
| POST | `/education/datasets/import` | **platform admin only** |
| POST | `/education/analyst/query` | teacher, admin |
| GET | `/education/analyst/history` | caller's own questions |

`trends` returns per-country points with their years; a missing year is absent from
the array. `comparisons` adds `difference_from_mean` and warns when the selected
countries' latest observations come from different years.

Gender gap: `gap = female − male`, in the indicator's own unit, with
`favours: female | male | equal`. Only years where **both** values exist produce a
point.

## 5. AI analyst

`POST /analyst/query` runs a fixed pipeline, not an open-ended model call:

1. detect the indicator from keywords;
2. detect countries by matching names against the catalogue (longest name first, so
   `Niger` cannot match inside `Nigeria`);
3. extract years;
4. query PostgreSQL for the observations;
5. build a factual list (`Nigeria 2015: 28 percent`) — the model never sees a
   question without these facts;
6. ask the existing orchestrator to *explain* those facts;
7. store question, evidence and answer in `analyst_queries`.

If step 4 returns nothing, the endpoint answers that the data is unavailable and
returns `evidence: []`. It does not estimate. The response always carries a note
that the figures are read from storage and only the explanation is generated.

## 6. Data quality, as imported

| Dataset | Rows | Observations | Blank cells | Missing codes |
|---|---:|---:|---:|---:|
| basic_edu_share | 468 | 936 | 0 | 136 |
| gender_edu_gap | 9,228 | 43,288 | 12,080 | 735 |
| learning_adjusted_years | 637 | 637 | 0 | 39 |
| out_of_school_children | 2,580 | 5,154 | 6 | 550 |
| **total** | **12,913** | **50,015** | **12,086** | **1,460** |

No duplicate `(entity, indicator, year)` rows existed in the source files, and none
are created by re-import.

**Licence:** none of the four files states one. The registry records that fact and
the API returns it; redistribution needs confirmation from the organizer.

## 7. Security

- Imports require the platform-admin role — verified by a test that a learner
  receives `403`. That test caught a real defect: the guard had been written in a
  form FastAPI ignores, so any signed-in user could trigger an import.
- The analyst stores the question and evidence but never sends learner data: the
  payload contains country names and indicator values only.
- Dataset files are read from a server-side path; no upload path is exposed.
- Every import and analyst query is recorded, so figures can be traced back.

## 8. Limitations

- Region and subregion are `null` for every entity: the files do not contain them
  and they were not invented.
- The out-of-school series has no Nigeria record.
- `learning_adjusted_years` is sparse (637 rows worldwide); trend charts show gaps
  rather than interpolating.
- Insights are deterministic comparisons, not causal claims. The module never
  asserts *why* a country's indicator has a particular value.
