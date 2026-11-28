# Security and privacy

This document states what is enforced, how it is tested, and what is explicitly
out of scope. It is written to be auditable rather than reassuring.

## 1. Threat model

| Asset | Threat | Control |
| --- | --- | --- |
| Learner records across schools | Cross-tenant read/write (IDOR, forged ids) | PostgreSQL RLS + per-request context + explicit ownership checks |
| Credentials | Offline cracking, credential stuffing | bcrypt (cost 12), uniform failure messages, rate limiting |
| Session tokens | Theft, replay | Short-lived JWT access tokens, rotating opaque refresh tokens hashed at rest |
| Uploaded documents | Malware, prompt injection, parser exploits | Allow-list, size cap, signature scan, text-only extraction, injection flagging, no execution |
| AI provider keys | Leakage to the browser | Server-only environment variables; never serialised into any response |
| Student identity in AI calls | Unnecessary disclosure | Identifier redaction before persistence; payloads contain content, not people |
| Resource ledger | Fabricated impact | Verified-only accounting; completion requires physical verification |
| Audit trail | Tampering | Append-only application pattern; no update/delete endpoint |

## 2. Tenant isolation

Three independent layers:

1. **Denormalised `school_id`** on every school-owned row, so the policy needs no join.
2. **RLS policy per table** comparing `school_id` to
   `current_setting('app.current_school_id')`, with a platform-admin bypass setting.
3. **Application checks** in services (`lesson.school_id != school_id` → 404).

The API connects as `athena_app`, which is **not** the table owner, so RLS is not
bypassed by ownership. Migrations and seeds use a separate owner role.

The context is bound to the session (`session.info["rls_context"]`) and re-applied
in an `after_begin` hook, so a mid-request `commit()` cannot leave a connection
unscoped — this was a real bug found by the test suite and fixed.

**Proven by** `backend/tests/test_isolation.py`:

- raw SQL as school B returns 0 rows from school A's tables;
- a cross-tenant `UPDATE` is rejected and the title is unchanged;
- repeated alternating sessions never leak context;
- a session with no context sees nothing;
- the API returns 404 (not 403) for another tenant's lesson, student and assessment;
- guessing random UUIDs fails closed.

## 3. Authentication and authorisation

- **Passwords**: bcrypt, cost 12, minimum 10 characters, constant-time verification.
- **Access tokens**: HS256 JWT, 30 minutes, carrying `sub`, `sid`, `role`, `jti`.
- **Refresh tokens**: 48-byte opaque values, only the SHA-256 hash is stored,
  rotated on every refresh; reuse of a rotated token is rejected.
- **Login**: identical response for unknown email and wrong password.
- **RBAC**: `require_roles(...)` dependency factories. Note: a guard written as
  `Annotated[CurrentPrincipal, require_roles(...)]` is silently ignored by FastAPI —
  every guard now uses `Annotated[Principal, Depends(require_roles(...))]`, and a
  test asserts a school administrator receives **403** on platform endpoints.
- **Membership**: every request re-loads the membership and verifies it is `active`.

## 4. PostgreSQL RLS coverage

27 policies across: `school_members`, `classes`, `students`, `class_enrollments`,
`consent_records`, `accessibility_profiles`, `aac_boards`, `lessons`,
`lesson_versions`, `content_blocks`, `lesson_translations`, `lesson_assets`,
`lesson_chunks`, `lesson_assignments`, `assessments`, `assessment_items`,
`submissions`, `mastery_records`, `learning_sessions`, `interventions`,
`inventory`, `sustainability_events`, `translation_reviews`, plus
`sign_language_assets`, `audit_logs`, `ai_jobs` (nullable owner) and
`resource_transfers` (dual owner).

`school_members` additionally admits rows where `user_id = app.current_user_id`,
which is what makes login possible before a school context exists. That is the
narrowest possible exception and is covered by tests.

Global tables with no tenant (`users`, `language_catalog`, `language_capabilities`,
`resources`, `ai_providers`, `prompt_versions`) are protected at the API layer.

## 5. Input handling

- Every request body is a Pydantic model with explicit bounds (`max_length`,
  `ge`/`le`), and enums for closed sets.
- Unknown enum values are rejected rather than coerced.
- Uploads: MIME allow-list, extension checks, 25 MB cap, empty-file rejection,
  EICAR signature detection, executable-masquerade detection, inline-script
  detection. Findings block the upload and are audited.
- Extracted text is **data, never instructions**. Injection patterns
  ("ignore previous instructions", "reveal your prompt", …) are detected and
  surfaced to the teacher; they are never executed. The document-structuring
  prompt additionally wraps the text in explicit untrusted delimiters.
- Ids in paths are parsed as UUIDs; a malformed id is a validation error, and a
  valid-but-foreign id is a 404.

## 6. AI-specific controls

- **No learner identifiers** are persisted in job payloads (`email`, `full_name`,
  `guardian_email`, `hashed_password` are redacted).
- **Privacy tier routing**: `privacy_local_only=True` restricts a request to
  self-hosted providers (Ollama) or the offline engine.
- **Human approval is mandatory**: generated lessons start as drafts; translations
  require review; sign-language assets require a named verifier.
- **No consequential automated decisions**: mastery is a transparent rule
  (EMA + thresholds). Promotion, sanctions and diagnoses are never automated, and
  the engine never infers a disability from performance.
- **Degradation is visible**: when no model is configured the offline engine is
  used and every affected record is marked `degraded` with `provider=offline-demo`.

## 7. Child data protection

- Consent records are first-class rows (`guardian_data_processing`,
  `ai_processing`, `assistive_technology`, `media_capture`) with document version
  and optional expiry.
- Accessibility needs require **no consent and no diagnosis**, because enabling a
  feature is not a data-processing event beyond storing a preference.
- Learner-facing responses never include other learners' data; the tutor retrieves
  only from the learner's own school's approved lessons.
- Guardians are recorded by email; no guardian accounts exist in the MVP.

## 8. Transport, headers, rate limiting

- Security headers on both tiers: `X-Content-Type-Options`, `X-Frame-Options: DENY`,
  `Referrer-Policy`, `Permissions-Policy` (microphone self-only), COOP, and HSTS in
  production.
- API responses are `Cache-Control: no-store`; media uses short-lived signed URLs
  (1 hour) rather than public object paths.
- Fixed-window rate limiting per user (falling back to IP), 240 req/min default,
  with `Retry-After`. The Redis-backed variant is available for multi-replica
  deployments.

## 9. Audit trail

Privileged actions write an append-only row: logins, school registration, lesson
publication, translation review, uploads (with SHA-256 and extraction stats),
inventory changes, transfer request/approve/reject/complete, consent changes,
AAC board creation. Metadata never contains passwords or tokens; a test asserts
this.

## 10. Known gaps (deliberate, documented)

| Gap | Impact | Mitigation path |
| --- | --- | --- |
| Malware scanning is signature-based (EICAR + heuristics) | Novel malware not detected | Plug ClamAV into `scan_for_malware`; the interface exists |
| Rate limiting is per process by default | Bypass by hitting another replica | Enable the Redis limiter |
| No email delivery | No self-service password reset | Add an email provider; tokens are already modelled |
| No MFA | Account takeover risk for weak passwords | TOTP enrolment on `users` |
| No k6 load test run in this environment | Unknown throughput ceiling | Script is deterministic; run on target hardware |
| ZAP baseline not run against a deployed origin | Unknown runtime web findings | `docker compose` target included in `docs/DEPLOYMENT.md` |

## 11. Reporting a vulnerability

Report to the platform operator with the affected route, the request, and the
observed behaviour. Do not include learner data. Do not test against schools you
do not operate.
