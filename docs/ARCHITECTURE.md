# ATHENA architecture

## 1. Shape of the system

ATHENA is a **modular monolith**: one deployable API, one worker, one web app, one
database. Modules communicate through the service layer, never through the
database of another module directly.

```mermaid
flowchart LR
  subgraph Browser
    PWA["Next.js PWA<br/>4 portals + offline"]
  end

  subgraph Edge
    Proxy["Next rewrite<br/>/backend/* -> API"]
  end

  subgraph API["FastAPI (modular monolith)"]
    Auth[Auth + RBAC]
    Lessons[Lesson Engine]
    Polyglot[Polyglot Pipeline]
    Access[Accessibility Engine]
    Adaptive[Adaptive Engine]
    Resources[Resource Intelligence]
    Orch[AI Orchestrator]
  end

  subgraph Workers
    Celery["Celery worker"]
  end

  subgraph Data
    PG[("PostgreSQL 17<br/>RLS per school")]
    Redis[("Redis")]
    Obj[("Object storage<br/>local or S3")]
  end

  subgraph Providers["Provider adapters"]
    LLM["OpenAI / Anthropic /<br/>Gemini / DeepSeek / Ollama"]
    Offline["Offline content engine"]
    TTS["Speech synthesis"]
    ASR["Speech recognition"]
  end

  PWA --> Proxy --> API
  API --> PG
  API --> Redis
  API --> Obj
  API -->|enqueue job| Redis
  Redis --> Celery
  Celery --> PG
  Celery --> Obj
  Orch --> LLM
  Orch --> Offline
  Orch --> TTS
  Orch --> ASR
```

Design rules that hold everywhere:

1. **Tenant first.** Every school-owned row carries `school_id`, and the database
   enforces isolation. Application filters are a second line, never the only one.
2. **Canonical content, derived variants.** A lesson has one canonical version.
   Translations and accessibility assets reference that version; they never fork
   the content.
3. **Nothing unreviewed is published.** AI output is a draft. A teacher approves a
   version; a teacher approves a translation; a human verifies a sign-language asset.
4. **Expensive work is asynchronous.** Generation, translation, audio and
   transcript jobs are rows in `ai_jobs`, executed by a worker, polled by the UI.
5. **Every AI call is recorded.** Provider, model, prompt key and version, tokens,
   cost, latency, fallback and degradation are all persisted.

## 2. Backend modules

| Module | Responsibility | Key files |
| --- | --- | --- |
| `core` | Settings, DB + RLS context, JWT, dependencies, error envelope, rate limiting | `config.py`, `db.py`, `deps.py`, `middleware.py` |
| `models` | 36 SQLAlchemy models across identity, language, lesson, learning, resource, AI | `models/*.py` |
| `ai` | Orchestration, routing, retries/fallback, prompt registry, embeddings, retrieval, offline engine | `orchestrator.py`, `prompts.py`, `embeddings.py`, `offline_engine.py` |
| `services` | Domain logic: lessons, translations, assessments, adaptive, resources, extraction, storage, jobs, pipeline, tutor | `services/*.py` |
| `api/v1` | HTTP surface, validation, authorisation | `api/v1/*.py` |
| `workers` | Celery application and the single `run_job` task | `workers/*.py` |

### Request lifecycle

```mermaid
sequenceDiagram
  participant B as Browser
  participant M as Middleware chain
  participant R as Router
  participant D as Dependencies
  participant S as Service
  participant PG as PostgreSQL

  B->>M: Bearer token + request
  M->>M: request id, security headers, decode token, rate limit
  M->>D: request.state.principal
  D->>PG: open transaction, set_config(app.current_school_id...)
  D->>PG: load user, verify membership
  D->>R: Principal(user, school_id, role)
  R->>S: validated payload
  S->>PG: tenant-scoped queries (RLS applies)
  S-->>R: domain result
  R-->>B: JSON envelope
```

The RLS context is bound to the SQLAlchemy session and **re-applied on every new
transaction** (`after_begin`). A `commit()` mid-request (for example before
dispatching a job) therefore cannot leak an unscoped connection.

### Job lifecycle

```mermaid
sequenceDiagram
  participant API
  participant DB as ai_jobs
  participant Q as Redis
  participant W as Celery worker
  participant P as Provider

  API->>DB: INSERT job (queued) + commit
  API-->>API: response 202 {job_id}
  API->>Q: enqueue(job_id, school_id)
  W->>Q: reserve
  W->>DB: open session WITH tenant context
  W->>P: call provider (retry -> fallback -> offline)
  P-->>W: structured JSON
  W->>DB: job succeeded + result + usage
  API->>DB: GET /ai/jobs/{id} (polled by the UI)
```

`school_id` travels with the job id because RLS would otherwise hide the job row
from the worker.

## 3. Data model

```mermaid
erDiagram
  schools ||--o{ school_members : has
  schools ||--o{ classes : has
  schools ||--o{ students : has
  students ||--o{ class_enrollments : joins
  classes ||--o{ class_enrollments : contains
  students ||--o{ accessibility_profiles : configures
  students ||--o{ submissions : submits
  students ||--o{ mastery_records : accumulates
  students ||--o{ learning_sessions : attends

  lessons ||--o{ lesson_versions : versions
  lesson_versions ||--o{ content_blocks : contains
  lesson_versions ||--o{ lesson_translations : localises
  lessons ||--o{ lesson_assets : supplies
  lessons ||--o{ lesson_assignments : assigns
  lessons ||--o{ lesson_chunks : indexes
  lessons ||--o{ assessments : assesses
  assessments ||--o{ assessment_items : contains
  assessments ||--o{ submissions : receives

  language_catalog ||--o{ language_capabilities : declares
  language_catalog ||--o{ language_glossaries : translates
  lesson_translations ||--o{ translation_reviews : reviewed_by

  resources ||--o{ inventory : stocked_as
  inventory }o--|| schools : owned_by
  resource_transfers }o--|| schools : from_school
  resource_transfers }o--|| schools : to_school
  resource_transfers ||--o{ sustainability_events : accounts_for

  ai_jobs }o--|| schools : scoped_to
  audit_logs }o--|| schools : scoped_to
```

Notable modelling decisions:

- **`school_id` is denormalised onto child tables** (`content_blocks`,
  `assessment_items`, `submissions`, …). It costs a column and buys direct,
  auditable RLS policies with no join in the policy expression.
- **`lesson_versions` are immutable.** Editing creates version *n+1* and leaves the
  published version untouched, so a learner's session never changes underneath them.
- **`lesson_translations` store block-level JSON** keyed by `block_key`, so a
  translator's correction can be applied to one block without rebuilding the whole
  lesson.
- **`resource_transfers` carry two tenant keys** (`school_id` = supplier,
  `to_school_id` = recipient). Its policy admits both sides.
- **`sustainability_events` belong to the receiving school** (the one that avoided
  buying new stock). The supplier's "units redistributed" figure is derived from
  completed transfers, so nothing is double counted.

## 4. AI orchestration

```mermaid
flowchart TD
  Task[Task request] --> Prompt[Look up versioned prompt]
  Prompt --> Chain{Provider chain}
  Chain -->|configured & healthy| P1[Primary model]
  Chain -->|unavailable| P2[Next provider]
  Chain -->|all unavailable| Off[Offline content engine]
  P1 --> Validate{Schema valid?}
  P2 --> Validate
  Validate -->|no, retryable| P1
  Validate -->|yes| Record[Record job: provider, tokens, cost, latency]
  Off --> RecordDegraded[Record job: degraded = true]
  Record --> Done[Return structured result]
  RecordDegraded --> Done
```

- Provider selection considers task type, configured credentials, privacy tier
  (`local` providers are the only option when a request is marked
  `privacy_local_only`) and fallback order.
- Prompts are code with explicit versions (`lesson.generate@1.2.0`), and the exact
  version is stored on the job.
- Provider payloads are redacted for identifiers (`email`, `full_name`,
  `guardian_email`, …) before being persisted.
- Grading, mastery and progression decisions are **deterministic**. No language
  model decides whether a learner advances.

## 5. Frontend architecture

```
app/
  (public)  /login /register /offline /accessibility-statement
  student/  dashboard, lessons, lesson reader, assessments, tutor,
            progress, accessibility, offline library
  teacher/  dashboard, lessons, studio (generate/upload), lesson editor,
            classes, learners, translation queue, performance
  admin/    overview, classes, people, inventory, redistribution, sustainability
  platform/ overview, schools, languages, providers, jobs, audit
```

- All data comes from the versioned REST API; there are no hardcoded statistics.
- `lib/a11y.tsx` owns the accessibility profile and applies it to
  `<html>` (`data-contrast`, `--athena-font-scale`, `--athena-caption-scale`,
  `data-reduced-motion`). Every surface inherits it, so combinations work.
- `lib/offline.ts` stores lesson bundles and queued submissions in IndexedDB.
  A queued answer is only removed after the server confirms it, and the UI states
  "saved on this device" until then.
- `lib/useResource.ts` centralises loading/error/refetch so no page invents its own
  data-fetching semantics.

## 6. Why a modular monolith

A single deployable keeps the transactional guarantees that matter here
(a transfer that moves stock between two schools must be atomic) while the module
boundaries and the `ai_jobs` indirection mean the worker, or a future
translation service, can be split out without touching domain logic.
