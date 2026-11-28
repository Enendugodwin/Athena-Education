# ATHENA

**Universal, AI-powered inclusive education platform.**

One lesson. 100+ languages. Different learning abilities. Personalised teaching.

ATHENA turns a single canonical lesson into many localised and accessible learning
experiences, measures understanding, adapts the teaching, and helps schools
redistribute surplus educational resources instead of wasting them.

> "No learner should be excluded because of their language, disability, learning
> pace or access to technology."


---

## Screenshots

<img src="docs/screenshots/09-lesson-with-diagram.png" width="820" alt="A lesson with a labelled diagram and its text description">

One lesson, rendered for a learner who needs the diagram described in words — the
picture and the description ship together.

| Learner | Teacher | School admin | Platform |
| --- | --- | --- | --- |
| <img src="docs/screenshots/08-student-dashboard.png" width="200" alt="Learner dashboard"> | <img src="docs/screenshots/04-lesson-editor.png" width="200" alt="Lesson editor"> | <img src="docs/screenshots/17-redistribution-recommendations.png" width="200" alt="Redistribution"> | <img src="docs/screenshots/20-language-registry.png" width="200" alt="Language registry"> |

[All 22 screenshots with captions →](docs/SCREENSHOTS.md)

---

## What actually works (verified, not asserted)

| Capability | Status | Evidence |
| --- | --- | --- |
| Canonical, versioned lesson model | Working | `backend/tests/test_lessons.py` |
| AI lesson generation + teacher upload (PDF/DOCX/PPTX/TXT/images) | Working | `test_lessons.py`, `test_units.py` |
| 149-language registry with per-capability support levels | Working | `test_translations.py` |
| Asynchronous translation jobs + deterministic QA gates | Working | `test_translations.py` |
| Human translation review before learners see a variant | Working | `test_translations.py` |
| Accessible learner reader (text alternatives, read-aloud, captions) | Working | e2e `athena.spec.ts` |
| Labelled diagram images for every diagram block | Working | `test_lessons.py`, e2e |
| Teacher-to-class and teacher-to-learner messaging | Working | `test_chat.py`, e2e |
| AAC symbol board, text-only answering, no microphone | Working | e2e `athena.spec.ts` |
| Adaptive mastery, re-teach generation, interventions | Working | `test_assessment.py` |
| Offline lesson bundles + idempotent submission sync | Working | `test_assessment.py`, e2e |
| Resource inventory, matching, transfer approval, sustainability ledger | Working | `test_resources.py` |
| Tenant isolation (API **and** PostgreSQL RLS) | Working | `test_isolation.py` |
| WCAG 2.2 AA checks (axe-core, keyboard paths) | Working | e2e accessibility suite |

### Honest boundaries

These are real limitations, recorded here rather than hidden:

- **Live generation is configured through OpenCode Go (`deepseek-v4.1-flash`).**
  Lesson generation and translation now run against a real model, record tokens,
  cost and latency, and store `degraded: false`. Without a key, ATHENA falls back
  to its **offline content engine** (curated library plus templates) and labels
  every affected response `provider: "offline-demo"`, `degraded: true`. See
  `docs/PROVIDERS.md` — note the plan's intended use before sending production
  learner traffic through it.
- **No text-to-speech provider is configured**, so server-side audio generation
  fails with an explicit `provider_unavailable` error and a hint. Learners can
  still use the browser's own speech synthesis (works offline, no server call).
- **pgvector is not available on this host.** Embeddings are stored as
  `double precision[]` and ranked with exact cosine similarity plus lexical
  scoring. Retrieval is real; it is not an approximate-nearest-neighbour index.
  See "Upgrading to pgvector" in `docs/DEPLOYMENT.md`.
- **Sign language is never generated.** Assets stay at `unverified` until a
  qualified human reviewer signs them off; the registry reports `none` until then.
- **Auth is the built-in JWT provider**, not Supabase Auth. The adapter boundary
  exists (`AUTH_PROVIDER`) but only `local` is implemented.

---

## Quick start

### 1. Infrastructure

PostgreSQL 17 and Redis are required. On Windows without Docker or admin rights
this repository was developed against portable builds (see
`scripts/setup-local.ps1`). With Docker:

```bash
docker compose up -d db redis
```

### 2. Backend

```bash
cd backend
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"     # Windows
# source .venv/bin/activate && pip install -e ".[dev]"   # macOS/Linux
cp .env.example .env                                # then edit JWT_SECRET
alembic upgrade head
python -m app.seeds.seed                            # demonstration data
uvicorn app.main:app --reload --port 8000
```

Two roles are used deliberately: `athena` owns the schema (migrations, seeds) and
`athena_app` is the runtime role that **Row Level Security actually applies to**.

### 3. Worker (asynchronous AI and media jobs)

```bash
cd backend
celery -A app.workers.celery_app.celery_app worker --loglevel=info --pool=solo -Q athena
```

`--pool=solo` is required on Windows; on Linux use `--concurrency=4`.

### 4. Frontend

```bash
cd frontend
npm install
npm run dev          # http://localhost:3000
```

The browser talks to `/backend/*`, which Next.js proxies to the API, so there is
no CORS dependency in the critical path.

### 5. Sign in

Demonstration accounts (password `AthenaDemo#2026`):

| Role | Email |
| --- | --- |
| Teacher | `teacher@greenfield.example.org` |
| Deaf learner | `student@greenfield.example.org` |
| Blind learner | `blind.learner@greenfield.example.org` |
| Non-speaking learner | `aac.learner@greenfield.example.org` |
| Learner with multiple requirements | `multi.learner@greenfield.example.org` |
| Yoruba-speaking learner | `yoruba.learner@greenfield.example.org` |
| School administrator | `admin@greenfield.example.org` |
| Platform administrator | `platform@athena.example.org` |

The seed creates three schools so redistribution matching has real stock on both
sides.

---

## Testing

```bash
# backend: 99 tests, real PostgreSQL, real RLS
cd backend && .venv/Scripts/python -m pytest -q

# frontend unit tests: 19 tests
cd frontend && npx vitest run

# end-to-end: 10 tests incl. axe-core and keyboard-only navigation
cd frontend && npx playwright test
```

The backend suite runs against a separate `athena_test` database built from the
real Alembic migrations, connected as the RLS-enforced role. No SQLite shortcut.

---

## Repository layout

```
backend/
  app/
    api/v1/         FastAPI routers (auth, org, lessons, assessment,
                    accessibility, resources, ai, learning, platform)
    ai/             orchestration, provider adapters, versioned prompts,
                    embeddings + hybrid retrieval, offline content engine
    core/           config, db + RLS context, auth, deps, errors, middleware
    models/         SQLAlchemy models (36 tables)
    services/       lesson, translation, assessment, adaptive, resources,
                    extraction, storage, jobs, pipeline, tutor, audit
    workers/        Celery app + tasks
    seeds/          language registry data + demonstration seed
  alembic/          migrations, including the RLS + grants migration
  tests/            pytest suite
frontend/
  app/              Next.js App Router: 34 routes across four portals
  components/       design system, app shell, lesson reader, AAC board
  lib/              typed API client, auth, accessibility, offline (IndexedDB)
  e2e/              Playwright + axe-core
docs/               architecture, API, security, deployment, demonstration
```

---

## Further reading

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — module map, data model, request lifecycle
- [`docs/API.md`](docs/API.md) — endpoint reference and error contract
- [`docs/SECURITY.md`](docs/SECURITY.md) — threat model, RLS design, privacy rules
- [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) — environments, Docker, scaling, backups
- [`docs/DEPLOYMENT-VERCEL.md`](docs/DEPLOYMENT-VERCEL.md) — Vercel frontend + containerised API
- [`docs/DEMO.md`](docs/DEMO.md) — the six required workflows, step by step
- [`docs/IMAGES.md`](docs/IMAGES.md) — how diagrams are generated, rendered and made accessible
- [`docs/MESSAGING.md`](docs/MESSAGING.md) — class and direct chat rooms, and the safety boundary
- [`docs/PROVIDERS.md`](docs/PROVIDERS.md) — provider configuration, gateway requirements, privacy tiers
- [`docs/TESTING.md`](docs/TESTING.md) — suites, what they prove, and what is not covered
- [`docs/REPOSITORY.md`](docs/REPOSITORY.md) — remote, SSH key, screenshot regeneration, release checklist
- [`docs/TROUBLESHOOTING.md`](docs/TROUBLESHOOTING.md) — symptom, cause and fix for the failures seen in practice

## Licence

Proprietary — ATHENA project. Third-party dependencies retain their own licences.
