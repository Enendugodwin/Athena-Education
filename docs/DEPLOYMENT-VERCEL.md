# Deploying on Vercel

Vercel hosts the **frontend**. The API, workers, database and Redis must run
somewhere that supports long-lived processes — Vercel serverless functions cannot
host FastAPI + Celery + PostgreSQL connections.

```
Browser ──▶ Vercel (Next.js, static + edge)
                │  HTTPS, CORS
                ▼
        API host (container)  ──▶ PostgreSQL
                │                   Redis
                └──▶ Celery workers (interactive + batch)
```

## 1. Deploy the backend first

Any container host works (Railway, Render, Fly.io, Hetzner, a VPS). It must expose
HTTPS and set:

```dotenv
ENVIRONMENT=production
PUBLIC_API_URL=https://athena-api.your-domain.org
FRONTEND_URL=https://athena-education.vercel.app
CORS_ORIGINS=https://athena-education.vercel.app
DATABASE_URL=postgresql+psycopg://…      # runtime role, RLS enforced
DATABASE_OWNER_URL=…                     # migrations only, then remove
REDIS_URL=rediss://…                     # managed Redis with TLS
JWT_SECRET=<48 random bytes>
STORAGE_BACKEND=s3                       # S3/R2, not local disk
S3_BUCKET=… S3_ENDPOINT=… S3_ACCESS_KEY=… S3_SECRET_KEY=…
AI_MODE=live
OPENCODE_API_KEY=…                       # or OPENAI_API_KEY / ANTHROPIC / etc.
```

Two processes: the API (`gunicorn app.main:app -k uvicorn.workers.UvicornWorker`)
and the workers:

```bash
celery -A app.workers.celery_app.celery_app worker --pool=solo -Q athena -n athena-interactive@%h
celery -A app.workers.celery_app.celery_app worker --pool=threads -c 2 -Q athena-batch -n athena-batch@%h
```

Run `alembic upgrade head` once as the owner role, then remove
`DATABASE_OWNER_URL` from the runtime environment.

## 2. Deploy the frontend

```bash
npm i -g vercel
cd frontend
vercel link                     # choose the Athena-Education project
vercel env add NEXT_PUBLIC_API_ORIGIN production
#   -> https://athena-api.your-domain.org
vercel --prod
```

Or connect the GitHub repository in the Vercel dashboard:

| Setting | Value |
| --- | --- |
| Framework preset | Next.js |
| Root directory | `frontend` |
| Build command | `npm run build` |
| Install command | `npm ci` |
| Output | `.next` (default) |
| Environment | `NEXT_PUBLIC_API_ORIGIN` |

`vercel.json` already pins the build, region (`lhr1`) and security headers.

### Why the API origin is a build-time variable

`NEXT_PUBLIC_*` values are inlined at build time. Changing the API host requires a
redeploy. This is deliberate: the browser talks to the API directly, so uploads are
not limited by a serverless proxy.

## 3. CORS

The API allows:

- everything in `CORS_ORIGINS` (your production domain);
- anything matching `CORS_ORIGIN_REGEX`, which defaults to
  `^https://([a-z0-9-]+\.)*vercel\.app$` so every preview deployment works without
  configuration.

Tighten it to your exact domain if you do not use previews:

```dotenv
CORS_ORIGIN_REGEX=^https://athena-education(-[a-z0-9-]+)?\.vercel\.app$
```

## 4. What to verify after the first deploy

```text
[ ] GET https://athena-api…/health returns {"status":"ok"}
[ ] Sign in works from the Vercel URL (no CORS error in the console)
[ ] Teacher → Studio → Generate → lesson opens
[ ] Upload a 20 MB PDF (this is the case that failed through a Next proxy;
    uploads go directly to the API, so it must succeed)
[ ] A lesson shows its photograph with the Wikimedia credit line
[ ] Refresh a lesson offline (PWA service worker)
```

## 5. Known constraints on Vercel

| Constraint | Effect | Mitigation |
| --- | --- | --- |
| Serverless body limit (4.5 MB) | Only applies to Next API routes — this app has none | Uploads go straight to the API |
| No long-running jobs | Generation and translation need a worker | Backend host runs Celery |
| 250 MB deployment | Next build for this app is well under | — |
| Regions | `lhr1` is pinned for UK/Nigeria latency | Change in `vercel.json` |

## 6. Rollback

`vercel rollback` promotes the previous deployment. The API is unaffected by a
frontend rollback, so a broken UI never takes the data layer with it.

## 7. Cost note

Vercel charges per deployment and bandwidth; the API and workers dominate cost
because model calls are billed per token. The image pipeline deliberately avoids a
paid image model: diagrams are SVG rendered locally and photographs come from
Wikimedia Commons under reusable licences.
