# ATHENA

**Demo Link : https://athena-education.vercel.app/login**

**Inclusive, AI-powered education — from evidence to better teaching decisions.**

ATHENA turns one canonical lesson into many localised, accessible learning experiences, checks what learners actually understood, helps teachers adapt, and lets schools reuse surplus materials instead of buying more. It also carries an **Education Intelligence** layer built on the four organizer datasets.

<img src="docs/screenshots/20-education-intelligence.png" width="900" alt="Education Intelligence dashboard with dataset KPIs, an evidence panel and indicator charts">

<p><em>Education Intelligence: 50,015 observations across 11 indicators and 208 countries, with provenance and a clearly labelled projection.</em></p>

---

## What the application does

| Capability | What you can do | Where |
| --- | --- | --- |
| **Education intelligence** | Explore 50,015 observations across 11 indicators and 208 countries; compare countries, view trends, gender gaps and data-quality provenance | `/education` |
| **Evidence & impact** | Switch between observed indicators, the solution map and a clearly labelled 2030 baseline | Dashboard panels |
| **Grounded AI analyst** | Ask plain-language questions; answers are computed from stored observations and cite the year and unit | `/education` → AI analyst |
| **Lesson studio** | Generate a structured lesson or upload existing material; edit blocks before publishing | `/teacher/studio` |
| **Assessment review** | Draft → review → approve → publish, with answer keys kept from learners | `/teacher/assessments` |
| **Robust grading** | Rubrics, accepted answers, proportional or all-or-nothing partial credit | Assessment builder |
| **Transparent mastery** | Quality-weighted, repeat-aware mastery with configurable thresholds | `/teacher/performance` |
| **Attendance** | Daily class register; unmarked stays unmarked, never assumed absent | `/teacher/attendance` |
| **Inclusive learning** | Captions, transcripts, read-aloud, AAC symbol board, optional browser voice input, accessibility presets | `/student/accessibility` |
| **Multilingual** | 149-language registry with per-capability support levels and human review | `/platform/languages` |
| **Resource reuse** | Inventory, surplus matching, transfer approval, physical verification and a sustainability ledger | `/admin/*` |
| **Tenant isolation** | PostgreSQL row-level security plus API authorisation tests | Backend |

---

## Screenshots

### Getting in

<img src="docs/screenshots/01-sign-in.png" width="820" alt="ATHENA sign-in page with email, password and school context">

*One sign-in for learners, teachers, school administrators and platform administrators. The form posts credentials instead of placing them in the URL.*

### Evidence and intelligence

<img src="docs/screenshots/02-teacher-dashboard.png" width="820" alt="Teacher dashboard with KPIs, recent lessons, class performance and the Evidence and impact panel">

*Teacher dashboard: teaching state at a glance, with the Evidence & impact panel directly below the KPIs.*

<img src="docs/screenshots/20-education-intelligence.png" width="820" alt="Education Intelligence page with dataset KPIs and indicator evidence tabs">

*Education Intelligence: 4 datasets, 50,015 observations, 208 countries, 11 indicators, with provenance and data-quality reporting.*

### Teaching and assessment

<img src="docs/screenshots/03-lesson-studio.png" width="820" alt="Lesson studio with topic, grade, objectives, duration, difficulty and language controls">

*Lesson Studio: generate from a topic or upload material you already teach.*

<img src="docs/screenshots/04-lesson-editor.png" width="820" alt="Lesson editor showing content blocks and accessibility metadata">

*Lesson editor: every block is editable, including diagram text alternatives.*

<img src="docs/screenshots/05-assessment-review.png" width="820" alt="Assessment review page showing draft state, questions, accepted answers and rubric">

*Assessment review: answer keys and rubrics are checked before learners can see them.*

<img src="docs/screenshots/07-performance.png" width="820" alt="Performance page showing mastery distribution, assessment averages and intervention recommendations">

*Performance: mastery bands, real assessment averages, and an explicit explanation of how mastery is calculated.*

<img src="docs/screenshots/06-attendance.png" width="820" alt="Attendance register with class and date selectors and per-learner attendance marks">

*Attendance: a teacher-recorded register. Recent platform activity is shown separately and is never treated as attendance.*

<img src="docs/screenshots/08-translations.png" width="820" alt="Translation review queue with quality checks and approval controls">

*Translations: machine output waits for human review; quality checks flag changed numbers and missing blocks.*

### Learning and accessibility

<img src="docs/screenshots/11-student-dashboard.png" width="820" alt="Learner dashboard with lessons, progress and accessibility entry points">

*Learner dashboard: assigned work, progress and accessibility settings in one place.*

<img src="docs/screenshots/12-lesson-reader.png" width="820" alt="Lesson reader showing readable blocks and a diagram with a text description">

*Lesson reader: content is readable, and diagrams always carry a written description.*

<img src="docs/screenshots/13-assessment.png" width="820" alt="Assessment question page with options, answer field and read-aloud control">

*Assessment: keyboard, touch or AAC; a microphone is never required.*

<img src="docs/screenshots/14-accessibility.png" width="820" alt="Accessibility settings with quick presets, text size, contrast, captions and AAC options">

*Accessibility: presets and individual controls can be combined for learners with multiple requirements.*

<img src="docs/screenshots/15-ai-tutor.png" width="820" alt="AI tutor conversation grounded in approved lessons with citations">

*AI tutor: answers only from assigned lessons, with citations and an explicit offline fallback.*

### People and classes

<img src="docs/screenshots/09-classes.png" width="820" alt="Classes page listing classes with grade level, join code and teacher assignment">

*Classes: join code, grade level and assigned teacher, with enrolment managed per class.*

<img src="docs/screenshots/10-learners.png" width="820" alt="Learners page listing learner records with grade, language and support links">

*Learners: each record links to that learner?s performance, language and accessibility settings. No diagnosis is stored.*

### School operations

<img src="docs/screenshots/16-school-overview.png" width="820" alt="School overview with teacher, learner, lesson and class counts, plus evidence panel">

*School overview: teaching, learning and resource position for one school.*

<img src="docs/screenshots/17-inventory.png" width="820" alt="Inventory page showing stock, need, condition and reorder levels">

*Inventory: stock against real need, with condition and priority.*

<img src="docs/screenshots/18-redistribution.png" width="820" alt="Redistribution page with recommended surplus matches and transfer states">

*Redistribution: surplus matched to shortages. Nothing moves without approval and physical verification.*

<img src="docs/screenshots/19-sustainability.png" width="820" alt="Sustainability page separating verified impact from projected impact">

*Sustainability: verified impact is kept separate from projections.*

### Platform

<img src="docs/screenshots/21-platform-overview.png" width="820" alt="Platform overview with school, user and usage counts">

*Platform overview: schools, users and AI usage across the estate.*

<img src="docs/screenshots/22-language-registry.png" width="820" alt="Language registry listing languages with declared support levels">

*Language registry: 149 languages, each with declared support levels. Sign language is reported as unavailable until verified by a human reviewer.*

<img src="docs/screenshots/23-ai-providers.png" width="820" alt="AI provider inventory showing configured and unconfigured providers with privacy tiers">

*AI providers: what is configured, what would leave the estate, and what is unavailable.*

<img src="docs/screenshots/24-audit-log.png" width="820" alt="Audit log listing privileged actions with actors and timestamps">

*Audit log: privileged actions are recorded.*

---

## Quick start

```bash
# infrastructure: PostgreSQL 17 + Redis
docker compose up -d db redis

cd backend
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"   # Windows
cp .env.example .env                              # then set JWT_SECRET
.venv/Scripts/alembic upgrade head
.venv/Scripts/python -m app.seeds.seed
.venv/Scripts/uvicorn app.main:app --port 8000

# worker (Windows needs --pool=solo)
.venv/Scripts/celery -A app.workers.celery_app.celery_app worker --loglevel=info --pool=solo -Q athena

cd ../frontend
npm install
npm run dev
```

Education data (optional, needed for the Intelligence views):

```bash
cd backend
.venv/Scripts/python -m app.scripts.import_education_datasets --directory "<path to the four CSVs>"
```

### Demonstration accounts

Password for all: `AthenaDemo#2026`

| Role | Email |
| --- | --- |
| Teacher | `teacher@greenfield.example.org` |
| Learner | `student@greenfield.example.org` |
| Blind learner | `blind.learner@greenfield.example.org` |
| Non-speaking learner | `aac.learner@greenfield.example.org` |
| School administrator | `admin@greenfield.example.org` |
| Platform administrator | `platform@athena.example.org` |

---

## Architecture

A modular monolith: one FastAPI API, one Celery worker, one Next.js app, PostgreSQL with row-level security, Redis for jobs.

- **Tenant first.** Every school-owned row carries `school_id`, and the database enforces isolation.
- **Canonical content, derived variants.** Translations and accessibility assets reference a lesson version; they never fork it.
- **Nothing unreviewed is published.** Lessons, translations and assessments have explicit review gates.
- **Every AI call is recorded.** Provider, model, tokens, cost, latency and fallback are persisted.
- **Aggregate data is separate.** Education indicators are national statistics, never attached to a learner.

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

---

## Testing

```bash
cd backend && .venv/Scripts/python -m pytest      # 155 tests, real PostgreSQL + RLS
cd frontend && npx vitest run                     # 20 unit tests
cd frontend && npx playwright test                # 14 browser tests (app must be running)
```

Backend tests run against a separate database built from the real Alembic migrations, connected as the RLS-enforced runtime role.

---

## Honest boundaries

- **Education indicators are context, not diagnosis.** They are not linked to individual learners, and ATHENA does not predict a learner’s future from them.
- **No causal claims.** A national indicator does not explain why a school or learner has a particular result.
- **The 2030 line is a baseline, not a forecast.** It is a linear extrapolation of 2010–2019 world out-of-school totals with a 90% band; policy, conflict, demography and counting differences are not modelled.
- **Sign language is never generated.** Assets stay unverified until a qualified reviewer signs them off.
- **No learner is required to use a microphone.** Voice input is optional; typing and AAC remain available.
- **Dataset licence is not stated** in the supplied files. Confirm reuse terms with the organizer before public redistribution.

---

## Documentation

[`ARCHITECTURE`](docs/ARCHITECTURE.md) · [`API`](docs/API.md) · [`SECURITY`](docs/SECURITY.md) · [`DEPLOYMENT`](docs/DEPLOYMENT.md) · [`PROVIDERS`](docs/PROVIDERS.md) · [`TESTING`](docs/TESTING.md) · [`DEMO`](docs/DEMO.md) · [`EDUCATION INTELLIGENCE`](docs/education-intelligence.md)

## Licence

Proprietary — ATHENA project. Third-party dependencies keep their own licences.
