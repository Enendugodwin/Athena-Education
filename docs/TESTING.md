# Testing

## Suites in this repository

| Suite | Command | Count | What it proves |
| --- | --- | --- | --- |
| Backend (pytest) | `cd backend && .venv/Scripts/python -m pytest` | 155 | API contracts, tenant isolation against real PostgreSQL RLS, translation QA, grading/rubrics, assessment review, adaptive mastery, attendance, resources, uploads |
| Frontend unit (vitest) | `cd frontend && npx vitest run` | 20 | Formatting, accessible UI contracts and optional browser voice-input behavior |
| End-to-end (Playwright) | `cd frontend && npx playwright test` | 14 | Teaching/learner workflows, assessment approval, axe-core and keyboard-only navigation |
| Load (k6) | `k6 run tests/load/k6-smoke.js` | — | Read-path latency under a ramping classroom-start profile |

## Backend test database

`backend/tests/conftest.py` creates `athena_test`, runs **the real Alembic
migrations** (including the RLS one), and connects as `athena_app` — the
non-owner role RLS applies to. There is no SQLite fallback, because a SQLite
fallback would make the isolation tests meaningless.

Each test truncates all tables, so tests are order-independent.

`JOB_BACKEND=sync` and `AI_MODE=offline` are set for determinism: jobs execute
inside the request and no network call is attempted.

## What is deliberately covered by a test

- A generated lesson always contains an explanation block, a summary and a diagram
  with `alt_text`.
- Publishing requires approval (409 otherwise); assigning requires publication.
- Learners never receive `correct_answer` or `explanation`.
- A low score creates a `foundational` mastery record, a `reteach` recommendation
  and an open intervention; generating a re-teach marks the intervention `actioned`.
- Assessment drafts are hidden from learners until review approval and publish;
  rubric points, accepted answers, partial-credit policy, assessment-quality
  weighting and repeated-attempt weighting are covered.
- Attendance is teacher/class scoped, remains unmarked until explicitly recorded,
  and records recent app activity separately from attendance.
- Offline submission replay with the same `client_submission_id` does not duplicate.
- Translation QA flags changed numbers, dropped formulas, missing blocks and
  glossary misses, and a degraded provider never yields an `approved` variant.
- A transfer cannot complete before approval, without physical verification, or by
  a non-supplying school; completion produces exactly one verified event.
- School B cannot read or write school A's rows **at the SQL level**.
- A school administrator receives 403 on platform endpoints (this caught a real
  dependency-injection bug during development).

## Assistive technology testing

Automated coverage is necessary but not sufficient. The release checklist also
requires manual passes with:

- **NVDA** (Windows, Firefox) — reading order, landmarks, form labels, live regions.
- **VoiceOver** (macOS/iOS Safari) — rotor navigation and switch control.
- **TalkBack** (Android Chrome) — touch exploration of the lesson reader.

Where a feature has not been verified with a real assistive technology, the
accessibility statement does not claim it has.

## Load testing

`k6` is not installed in the development environment used for this build, so the
k6 profile has not been executed here. The script and thresholds are provided so
the operator can run it on target hardware; do not quote performance numbers that
were never measured.

## Security testing

The OWASP ZAP baseline scan has not been run against a deployed origin in this
environment. To do it:

```bash
docker run --rm -t ghcr.io/zaproxy/zaproxy:stable zap-baseline.py \
  -t http://host.docker.internal:8000/api/v1/meta -r zap-report.html
```

Treat the authenticated surface separately: ZAP's baseline is unauthenticated, so
the tenant-isolation tests in `tests/test_isolation.py` are the primary control for
authorisation logic.
