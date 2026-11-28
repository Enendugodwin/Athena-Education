# Troubleshooting

Symptom-first notes from running this deployment. Each entry records what was
actually observed, not a guess.

---

## "I cannot generate lessons"

**Observed:** the studio accepted the request and returned a job id, but the
lesson only appeared minutes later — long after any reasonable person would
conclude it had failed.

**Measured** (`ai_jobs`), before the fix:

| Job | Waited in queue | Work time |
| --- | --- | --- |
| `lesson_generation` | **139 s** | 49 s |
| `translation` (2 languages) | 46 s | **166 s** |
| `diagram_generation` | 166 s | <1 s |

**Cause:** one Celery worker with `--pool=solo` served a single FIFO queue. A
lesson translation (28–166 s per lesson, because each language is a separate
reasoning-model call) sat in front of an interactive generation.

**Fix:**

1. Two queues. `athena` carries anything a person is waiting for
   (`lesson_generation`, `document_structuring`, `diagram_generation`,
   `chat_translation`, `audio_generation`, `transcript_generation`,
   `simplified_explanation`). `athena-batch` carries `translation` only.
2. Two workers, so neither starves the other:

   ```bash
   # interactive: one job at a time, start immediately
   celery -A app.workers.celery_app.celery_app worker \
     --pool=solo -Q athena -n athena-interactive@%h

   # batch: translations, two at a time
   celery -A app.workers.celery_app.celery_app worker \
     --pool=threads --concurrency=2 -Q athena-batch -n athena-batch@%h
   ```

3. The studio now shows a live status line — "Queued — waiting for a worker",
   "Writing the lesson", elapsed seconds — plus an explicit note that generation
   takes 30–60 s. A slow job no longer looks like a dead button.

**Result:** generation starts immediately and the editor opens in ~45 s.

### If it still does not appear

| Check | Command | Meaning |
| --- | --- | --- |
| Worker alive? | `celery -A app.workers.celery_app.celery_app inspect active` | no reply → worker down |
| Queue depth | `redis-cli llen athena` | climbing → worker not consuming |
| Job record | job `status` + `error_message` in `/platform/jobs` | `failed` shows the provider's reason |

---

## Generation succeeds but falls back to "offline-demo"

**Observed:** a job returned `degraded: true` with
`error: opencode request failed: [Errno 11001] getaddrinfo failed`.

**Cause:** a DNS blip. The provider chain retried twice over ~1 second, gave up
and degraded.

**Fix:** network/DNS errors now back off 1.5 s → 3 s → 6 s with three attempts
instead of two, and only then degrade. A transient outage no longer costs the
teacher a model-generated lesson.

**Note:** degrading is not a failure. The lesson is still produced and clearly
labelled `provider: "offline-demo"`, `degraded: true`. Nothing pretends the model
answered.

---

## A job is `truncated` or the JSON is missing

Reasoning models spend part of `max_tokens` on hidden deliberation. With a 2 400
token budget the response ended mid-string (`finish_reason: length`).

The orchestrator now detects `truncated` and `empty_content`, doubles the budget
up to 16 000 and retries, rather than reporting a misleading "did not return JSON".

---

## A lesson has no diagram image

Images are attached per block by `block_key`. Check, in order:

1. The lesson has a `diagram` block at all — a lesson without one legitimately has
   no image.
2. The asset exists: `GET /api/v1/lessons/{id}/assets?kind=diagram`.
3. The image renders: the signed URL expires after an hour, so an old tab can show
   a broken image. Reload the page.
4. Backfill lessons created before the feature:

   ```bash
   .venv/Scripts/python scripts/generate_diagrams.py
   ```

---

## Learners see untranslated or hybrid text

Hybrid text (`A labelled feuille`) is the signature of the **offline** engine's
glossary substitution being approved as if it were a translation.

The seed no longer approves offline-produced variants; only a real model's output
can be approved. If such a variant already exists, reject it in
`/teacher/translations` and re-request the translation with a provider configured.

---

## Chat messages are not translated

Translation is asynchronous and per-room. Check:

| Cause | Signal |
| --- | --- |
| Everyone in the room shares a language | `available_languages: []`, `translated: false` — correct |
| No model configured | job logs "skipping chat translation: no model provider configured" |
| Provider echoed the source text | job logs "provider returned the source text" |
| `chat_translation` queue backed up | `redis-cli llen athena` |

In every one of those cases the message is delivered untranslated rather than
being presented as a translation that did not happen.

---

## `GET /api/v1/dashboard/student` returns 422

Historically caused by a dependency alias used in an annotation but never
imported; FastAPI treated `principal` as a required query parameter. Guarded now
by `tests/test_routes.py`, which asserts no injected dependency appears as a query
parameter in either the dependant graph or the generated OpenAPI schema.

---

## Images 404 after a rebuild

Asset URLs are signed with a one-hour expiry and the API host from
`PUBLIC_API_URL`. If that variable changes (for example moving from
`localhost:8000` to a real host), old URLs stop working. Reload the page to mint
fresh ones.

---

## Web app shows a stale page after a deploy

`next start` serves the built output; a rebuild requires a restart, and browsers
cache the HTML shell. Hard-refresh once. The API already sends
`Cache-Control: no-store` for every `/api/v1` response, and the service worker
never caches API traffic or signed assets.
