# Deployment

## 1. Environments

| Variable | Development | Production |
| --- | --- | --- |
| `ENVIRONMENT` | `development` | `production` (disables `/docs`) |
| `JWT_SECRET` | random 48 bytes | random 48 bytes from a secret manager |
| `DATABASE_URL` | `…athena_app` | pooled connection string, TLS required |
| `DATABASE_OWNER_URL` | `…athena` | **not** present at runtime if migrations run separately |
| `RLS_ENABLED` | `true` | `true` (never disable) |
| `JOB_BACKEND` | `celery` or `sync` | `celery` |
| `AI_MODE` | `auto` | `live` (fail loudly if unconfigured) |
| `STORAGE_BACKEND` | `local` | `s3` |

Full list: `backend/.env.example`.

## 2. Docker

```bash
docker compose up -d --build
docker compose exec api alembic upgrade head
docker compose exec api python -m app.seeds.seed
```

`docker-compose.yml` runs: `db` (PostgreSQL 17), `redis`, `api`, `worker`, `web`.
The database image is plain PostgreSQL; see "pgvector" below if you need it.

## 3. Migrations

```bash
alembic upgrade head          # as the owner role
alembic downgrade -1          # one step back
alembic revision --autogenerate -m "describe the change"
```

Migrations run in a transaction. The RLS migration (`b7c1e0f2a9d4`) creates 27
policies and grants the runtime role exactly `SELECT, INSERT, UPDATE, DELETE` plus
sequence usage.

**Never run migrations as `athena_app`.** It does not own the tables and cannot
alter them, which is the point.

## 4. Backend (container or VM)

```bash
gunicorn app.main:app -k uvicorn.workers.UvicornWorker -w 4 -b 0.0.0.0:8000
```

Health probe: `GET /health` (`200` when the database answers).

Workers — two of them, on two queues:

```bash
# interactive: lesson generation, diagrams, captions, chat translation
celery -A app.workers.celery_app.celery_app worker \
  --loglevel=info --pool=solo -Q athena -n athena-interactive@%h

# batch: lesson translation (a minute or more per language)
celery -A app.workers.celery_app.celery_app worker \
  --loglevel=info --pool=threads --concurrency=2 -Q athena-batch -n athena-batch@%h
```

Queue routing is per job kind (`services/jobs.py:queue_for`). Running a single
worker on a single queue is what makes lesson generation appear to hang behind a
translation — see `docs/TROUBLESHOOTING.md`.

Windows hosts: `--pool=solo` (prefork is unavailable). Beat (token purge) can be
added with `celery -A … beat`.

## 5. Frontend

```bash
cd frontend
npm ci
npm run build
npm run start        # or deploy the .next output to Vercel
```

Set `API_PROXY_TARGET` to the API origin so `/backend/*` rewrites correctly.
`NEXT_PUBLIC_API_BASE` may be used instead if you prefer a direct cross-origin
call (the API must then list the frontend origin in `CORS_ORIGINS`).

The build uses `--webpack`; the default Turbopack build requires a newer Node
release than some target hosts provide.

## 6. Object storage

`STORAGE_BACKEND=local` writes under `STORAGE_LOCAL_ROOT`. For S3-compatible
storage set the five `S3_*` variables and install the optional extra:

```bash
pip install "athena-api[s3]"
```

Objects are never public. Delivery goes through `GET /assets/{token}` with an
expiring signed token.

## 7. pgvector (optional upgrade)

This environment has no `vector` extension, so embeddings live in
`double precision[]` and are ranked exactly. To switch:

1. `CREATE EXTENSION vector;` in the database.
2. Add a migration that casts `lesson_chunks.embedding` to `vector(1536)` (or keep
   384 for the hashing provider) and adds an HNSW index.
3. Set `PGVECTOR_ENABLED=true` and re-index lessons
   (`POST /lessons/{id}/publish` re-indexes).

The retrieval interface (`app/ai/embeddings.py:hybrid_rank`) is unchanged; only the
candidate query becomes vector-native.

## 8. Scaling notes

| Pressure | Action |
| --- | --- |
| Many AI jobs | Add workers; jobs are idempotent and leased from Redis |
| Read load on lessons | Add a read replica; every query is tenant-scoped so replica lag cannot cross tenants |
| Large translation batches | Already chunked and capped by `MAX_TRANSLATION_BLOCKS` |
| Rate limiting across replicas | Enable the Redis limiter |
| Media volume | Move to S3 and front with a CDN for signed URLs |

## 9. Backups and retention

- `pg_dump --format=custom` nightly; verify a restore quarterly.
- Retention: `AUDIT_RETENTION_DAYS` (730) and `STUDENT_DATA_RETENTION_DAYS` (1095)
  are configured; enforcement is a scheduled job in the operator's control.
- Refresh tokens are purged hourly by the Celery beat task.

## 10. Pre-flight checklist

```text
[ ] JWT_SECRET generated and stored in the secret manager
[ ] RLS_ENABLED=true and the API connects as a non-owner role
[ ] alembic upgrade head applied
[ ] AI_MODE=live and at least one provider configured (or offline mode accepted and communicated)
[ ] Redis reachable from API and worker
[ ] Storage backend writable; signed URL host matches PUBLIC_API_URL
[ ] HTTPS terminated in front of both tiers
[ ] Web GUI/API not exposed without authentication at the edge
[ ] Backup + restore rehearsed
[ ] Accessibility statement reviewed for this deployment
```
