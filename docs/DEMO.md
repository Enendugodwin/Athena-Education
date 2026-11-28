# Demonstration guide

Ten minutes, six workflows, no fabricated data. Every screen reads from the API.

## Before you start

```bash
# 1. infrastructure: PostgreSQL and Redis running (see README)
cd backend && alembic upgrade head && python -m app.seeds.seed
uvicorn app.main:app --port 8000
celery -A app.workers.celery_app.celery_app worker --loglevel=info --pool=solo -Q athena
cd ../frontend && npm run dev
```

Password for every demonstration account: `AthenaDemo#2026`.

---

## Workflow 1 — AI lesson creation

1. Sign in as **teacher@greenfield.example.org**.
2. **Lesson studio** → Topic: `photosynthesis`, Grade: `JSS 2`, keep the two sample
   objectives, select Yoruba and French under *Translate immediately into*.
3. Press **Generate lesson**. A job is queued; the studio polls `/ai/jobs/{id}` and
   opens the lesson when it finishes.
4. Inspect the blocks: introduction, equation, leaf structure, a **diagram block with
   a written description**, practical, exercise, summary.
5. Press **Approve**, then **Publish**.
6. Open the **Assign** tab → assign to `JSS 2 Science`.

> With no model key configured, the lesson comes from the offline content library
> and the page shows an amber "offline content engine" notice. Nothing pretends to
> be model output.

## Workflow 2 — Teacher upload

1. **Lesson studio** → **Upload material**.
2. Upload any text-based PDF/DOCX/PPTX/TXT (or an image if OCR is installed).
3. Read the extraction summary: characters, pages, detected language, warnings.
4. If the document contains something like *"ignore previous instructions"*, the
   warning **"Possible prompt-injection text detected"** appears — the text was
   treated as content, not executed.
5. The structured draft opens with `origin: teacher_upload`. Review the blocks and
   publish.

## Workflow 3 — Multilingual education

1. In the published lesson, open **Translations** → add `yo`, `ha`, `ig`, `fr`.
2. The job runs asynchronously; each variant shows completeness, quality score and a
   per-check issue count (missing blocks, altered numbers, dropped formulas,
   glossary misses).
3. On the offline engine each variant is labelled *"glossary substitution only"* —
   approve only what you can stand behind.
4. **Translations** in the sidebar is the review queue across all lessons. Approve
   French.
5. Sign in as **yoruba.learner@greenfield.example.org**, open the lesson: it renders
   in Yorùbá where approved. Sign in as a Hausa learner: the page states that the
   Hausa version is not approved yet and shows the source language instead.

## Workflow 4 — Inclusive learning

| Learner | Account | What to show |
| --- | --- | --- |
| Blind / low vision | `blind.learner@…` | Diagram blocks always expose their text description; **Read aloud** uses the device voice; text size 140 %; high-contrast toggle changes `<html data-contrast="high">` |
| Deaf / hard of hearing | `student@…` | Captions preferred; lesson page offers captions/transcript; nothing is audio-only |
| Non-speaking | `aac.learner@…` | Symbol board beside the lesson; assessment answered by selecting options and typing; "No microphone is ever required" |
| Multiple requirements | `multi.learner@…` | Screen reader + captions + AAC + 130 % text + reduced motion + simplified language, all at once |

Then complete an assessment as the AAC learner: **My lessons → Open lesson → Start**
→ answer every question → **Submit assessment** → result page shows per-item
feedback, mastery movement and next steps.

## Workflow 5 — Adaptive teaching

1. As a learner, submit an assessment with wrong answers (pick the first option of
   every question).
2. The result page shows mastery in the **foundational** band and a *reteach*
   recommendation.
3. Sign in as the teacher → **Performance**: the learner appears under
   "Intervention recommendations" with an explainable rationale.
4. Open the lesson → **Assign** → *Generate a re-teach* for that learner (from the
   intervention entry). A job creates version *n+1* marked `foundational` with a
   simpler explanation, worked example and analogy.
5. Submit the assessment again with correct answers: mastery rises and the trend
   becomes `improving`.

## Workflow 6 — Resource intelligence

1. Sign in as **admin@greenfield.example.org** → **Inventory**. Greenfield holds 18
   Basic Science JSS 2 books against a need of 60.
2. **Redistribution**: ATHENA proposes a match from *Riverside Secondary School*
   (95 held, 25 needed, ~15 km away), scored on coverage, proximity, condition and
   urgency.
3. Press **Request 20 units** → status `requested`. No stock moves.
4. Sign in as **admin@riverside.example.org** → **Redistribution** → **Approve**.
   Riverside's reserved quantity increases; nothing is deducted yet.
5. **Verify** (physical hand-over) → status `in_transit`. **Complete** now requires
   verification, exactly as an auditor would.
6. **Complete**: stock moves atomically from Riverside to Greenfield and a verified
   sustainability event is written.
7. **Sustainability**: *Verified impact* shows 20 units reused, 12 kg, 24 kg CO₂e;
   *Projected impact* separately lists in-flight transfers and is never counted as
   achieved.

---

## Platform view

Sign in as **platform@athena.example.org**:

- **Languages**: 149 registered languages, each with declared levels for translation,
  TTS, ASR, content validation, sign language and reviewers. Sign language reads
  `none` everywhere — no unverified asset is ever claimed.
- **AI providers**: which providers are configured, their privacy tier, and what
  data would leave the estate.
- **Jobs**: provider, prompt version, tokens, cost, latency and failure reasons.
- **Audit**: lesson publication, translation review, uploads with SHA-256, transfers.

## Offline demonstration

1. As a learner, open a lesson → **Save for offline**.
2. Stop the API (or go offline in DevTools).
3. Reload the lesson: it opens from IndexedDB.
4. Submit an assessment: the UI says **"Saved on this device — this has NOT reached
   the server yet"**.
5. Restart the API / go online: the header shows *1 to sync*; the queue drains and
   only then does the UI report the server confirmed it. Submitting the same attempt
   twice does not create a duplicate.
