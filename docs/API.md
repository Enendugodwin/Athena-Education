# ATHENA API reference (v1)

Base path: `/api/v1`. Interactive docs: `/docs` (disabled when
`ENVIRONMENT=production`). OpenAPI schema: `/openapi.json`.

## Conventions

- **Auth**: `Authorization: Bearer <access_token>`. Access tokens last
  `ACCESS_TOKEN_MINUTES`; refresh tokens are opaque, hashed at rest, rotated on use.
- **Tenancy**: the token carries the active `school_id`. Every response is scoped to
  it; PostgreSQL RLS enforces the same boundary.
- **Errors** always use one envelope:

```json
{
  "error": {
    "code": "conflict",
    "message": "A lesson must be approved before it is published",
    "details": null,
    "request_id": "3f1c…"
  }
}
```

| Status | `code` | Meaning |
| --- | --- | --- |
| 400 | `bad_request` | Malformed request |
| 401 | `unauthorized` | Missing/expired token, bad credentials |
| 403 | `forbidden` | Authenticated but not permitted |
| 404 | `not_found` | Missing **or** in another tenant (never leak existence) |
| 409 | `conflict` | Illegal state transition |
| 409 | `capability_unavailable` | Requested capability is not configured |
| 422 | `validation_failed` | Schema validation; `details` lists fields |
| 429 | `rate_limited` | `Retry-After` header set |
| 503 | `provider_unavailable` | External capability is not configured |

## Authentication

| Method | Path | Notes |
| --- | --- | --- |
| POST | `/auth/register-school` | Creates school + first administrator, returns tokens |
| POST | `/auth/login` | `{email, password, school_id?}` |
| POST | `/auth/refresh` | Rotates the refresh token; old one is revoked |
| POST | `/auth/logout` | Revokes a refresh token |
| GET | `/auth/me` | User, memberships, active school, student id |
| POST | `/auth/switch-school/{school_id}` | New scoped token for another membership |
| PATCH | `/auth/password` | Requires the current password |

## Organisation

| Method | Path | Role |
| --- | --- | --- |
| GET | `/schools` | any (platform admin sees all) |
| GET | `/schools/current` | any |
| PATCH | `/schools/current` | school admin |
| GET | `/schools/overview` | school admin |
| GET/POST | `/classes` | teacher, admin |
| GET/PATCH | `/classes/{id}` | teacher, admin |
| DELETE | `/classes/{id}` | school admin |
| GET | `/classes/{id}/students` | teacher, admin |
| POST | `/classes/{id}/enrollments` | teacher, admin |
| DELETE | `/classes/{id}/enrollments/{student_id}` | teacher, admin |
| GET/POST | `/students` | teacher, admin |
| GET | `/students/{id}` | any (learner: self only) |
| PATCH | `/students/{id}` | teacher, admin |
| GET/POST | `/students/{id}/consent` | teacher, admin |
| GET/POST | `/users` | school admin |
| PATCH | `/users/{id}` | school admin |
| GET | `/dashboard/student` | student |

## Lessons

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/lessons` | learners see only published + assigned |
| POST | `/lessons` | Manual create |
| POST | `/lessons/generate` | **202** `{job_id}` — AI generation job |
| GET | `/lessons/{id}` | Versions, translations, assets, assessments |
| PATCH | `/lessons/{id}` | Metadata |
| POST | `/lessons/{id}/versions` | New immutable version |
| GET | `/lessons/{id}/versions` | Version history |
| POST | `/lessons/{id}/approve` | `?version_id=` optional |
| POST | `/lessons/{id}/publish` | Requires approval; indexes RAG chunks |
| POST | `/lessons/{id}/assign` | `{class_id \| student_id, due_date?}` |
| GET | `/lessons/{id}/content` | Language-resolved learner view |
| GET | `/lessons/{id}/offline-bundle` | Everything needed offline |
| POST | `/lessons/{id}/simplify` | **202** adaptive re-teach job |
| POST | `/lessons/{id}/audio` | **202** TTS job (needs a provider) |
| POST | `/lessons/{id}/captions` | **202** VTT generation job |
| GET | `/lessons/{id}/assets` | `?kind=audio\|captions\|…` |

### Learner content resolution

`GET /lessons/{id}/content?language=yo` returns:

```json
{
  "language": "yo",
  "language_available": false,
  "fallback_used": true,
  "translation_status": null,
  "blocks": [ … canonical blocks … ]
}
```

`fallback_used: true` means no **approved** translation exists for that language;
the canonical source language is served and the learner is told so. The API never
silently substitutes machine output for an unapproved variant.

## Translations

| Method | Path | Notes |
| --- | --- | --- |
| POST | `/lessons/{id}/translations` | **202** `{languages: [...]}`; unknown codes are rejected synchronously with 404 |
| GET | `/lessons/{id}/translations` | All variants for the lesson |
| GET | `/translations/review-queue` | Pending review across lessons |
| GET | `/translations/{id}` | One variant |
| PATCH | `/translations/{id}` | Teacher correction (block-level) |
| POST | `/translations/{id}/review` | `approved` \| `changes_requested` \| `rejected` |

Every variant carries `completeness`, `quality_score` and `quality_report` with
per-check counts (missing, empty, numbers, formulas, glossary).

## Assessments and learning

| Method | Path | Notes |
| --- | --- | --- |
| GET/POST | `/assessments` | Teacher view includes answer keys |
| GET | `/assessments/{id}` | **Learners never receive answer keys** |
| POST | `/assessments/{id}/submissions` | Grades, updates mastery, returns recommendations |
| GET | `/assessments/{id}/submissions` | Teacher: all attempts |
| GET | `/submissions/{id}` | Owner or staff |
| POST | `/submissions/sync` | Idempotent offline batch (requires `client_submission_id`) |
| GET | `/mastery` | Learner's own topic mastery |
| GET | `/students/{id}/mastery` | Staff view |
| GET | `/interventions` | Open recommendations |
| PATCH | `/interventions/{id}` | `open` \| `actioned` \| `dismissed` |
| GET | `/classroom/performance` | Real aggregated averages |
| POST/PATCH | `/learning-sessions`, `/learning-sessions/{id}` | Time on task |
| GET | `/me/sessions` | Learner's recent sessions |

## Accessibility

| Method | Path | Notes |
| --- | --- | --- |
| GET/PUT | `/me/accessibility` | Upsert the active profile |
| GET/POST | `/me/accessibility/profiles` | Multiple named profiles |
| POST | `/me/accessibility/profiles/{id}/activate` | |
| DELETE | `/me/accessibility/profiles/{id}` | Cannot delete the active one |
| GET | `/accessibility/capabilities` | What this deployment can actually do |
| GET/POST | `/aac-boards` | Boards |
| POST | `/aac-boards/template` | Starter core-word board |
| GET/PATCH | `/aac-boards/{id}` | |

## AI

| Method | Path | Notes |
| --- | --- | --- |
| POST | `/tutor/ask` | RAG answer with citations and confidence |
| GET | `/ai/jobs`, `/ai/jobs/{id}` | Job ledger |
| POST | `/ai/jobs/{id}/retry` | Re-queue a failed job |
| GET | `/ai/providers` | Configured / unconfigured, privacy tier |
| GET | `/ai/usage` | Tokens, cost, latency, failures, degraded count |
| GET | `/languages` | Registry (`?minimum_level=level_2`) |
| GET | `/languages/{code}` | Declared **and** effective capabilities |

## Resources

| Method | Path | Notes |
| --- | --- | --- |
| GET/POST | `/resources` | Catalogue |
| GET/POST | `/inventory` | School stock (upsert by resource + condition) |
| PATCH | `/inventory/{id}` | Recount |
| GET | `/inventory/shortages` | `needed > quantity` |
| GET | `/inventory/surplus` | Unreserved beyond need |
| GET | `/transfers` | Both directions (RLS admits both schools) |
| GET | `/transfers/recommendations` | Scored matches from other schools' real stock |
| POST | `/transfers` | Creates a request; **never moves stock** |
| POST | `/transfers/{id}/approve` | Supplying school only; reserves stock |
| POST | `/transfers/{id}/reject` | Releases the reservation |
| POST | `/transfers/{id}/verify` | Physical hand-over confirmed |
| POST | `/transfers/{id}/complete` | Atomic two-tenant stock movement + ledger event |
| GET | `/sustainability/summary` | Verified **and** estimated, separately |
| GET | `/sustainability/events` | The ledger |

## Platform administration

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/platform/overview` | Real counts across tenants |
| GET/POST | `/platform/schools` | |
| GET | `/platform/users` | With memberships |
| GET | `/platform/audit` | Filter by school / action |
| GET | `/platform/jobs` | All tenants |
| GET | `/platform/languages` | Full registry with capabilities |
| PATCH | `/platform/languages/{code}/capabilities/{capability}` | Change a declared level |
| POST | `/platform/providers/{key}/toggle` | Enable/disable |
| GET | `/platform/health` | DB, Redis, storage, TTS |

## System

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/health` | Liveness + DB |
| GET | `/meta` | Features, providers, privacy flags |
| GET | `/assets/{token}` | Signed, expiring object delivery |

## Pagination and limits

List endpoints accept `limit` (bounded per route) and, where useful, `offset`.
Uploads are capped by `UPLOAD_MAX_BYTES` (25 MB default). Request bodies are
validated by Pydantic; unknown fields are rejected where the schema is strict.
