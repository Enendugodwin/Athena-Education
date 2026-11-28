# Repository and release workflow

## Remote

| | |
| --- | --- |
| Repository | https://github.com/Enendugodwin/Athena-Education |
| Default branch | `main` |
| Authenticated remote | HTTPS (Git Credential Manager) |
| Dedicated SSH key | `~/.ssh/athena_education` |

## Naming collisions

The repository is called `Athena-Education`, but the working directory is
`Athena`. Git does not care; only the remote URL matters.

## Pushing

HTTPS is configured and working:

```bash
git push origin main
```

### Switching to the dedicated SSH key

A project-specific key exists so this repository does not depend on a shared
credential:

```
ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIBfq2iCRYtIZ0rO9OQKMDdOyp3HMnqB3LNntC61GFyKh athena-education-deploy
```

To use it:

1. GitHub → **Settings → Deploy keys → Add deploy key**, paste the line above and
   tick **Allow write access**.
2. Switch the remote:

```bash
git remote set-url origin git@github.com:Enendugodwin/Athena-Education.git
```

Deploy keys are per-repository, so this key grants nothing outside this project.
Do not reuse it for another repository.

> Note: the existing `~/.ssh/id_ed25519_github` is a **deploy key for a different
> repository**, not an account key. GitHub greeted it as
> `Enendugodwin/Godwin-Enendu`, and pushing this project with it returns
> `Permission to Enendugodwin/Athena-Education.git denied to deploy key`. That is
> expected behaviour, not a misconfiguration.

## Regenerating the screenshots

The 22 images in `docs/screenshots/` are produced by a Playwright spec that drives
the real UI against the seeded demonstration school:

```bash
# backend + worker + web must be running, and the demo data seeded
cd frontend
npx playwright test screenshots
```

They are committed because GitHub renders them directly from the README, and
because a reviewer should be able to see the product without running it.

## What is deliberately not committed

`backend/.env`, uploads, Playwright traces and `test-results/`, and the portable
PostgreSQL/Redis runtime (`~/athena-stack`). `.gitignore` enforces this; `.env.example`
documents every variable instead.

## Release checklist

```text
[ ] git status is clean
[ ] backend pytest green           (cd backend && pytest)
[ ] frontend vitest green          (cd frontend && npx vitest run)
[ ] frontend build green           (cd frontend && npm run build)
[ ] full e2e green                 (cd frontend && npx playwright test)
[ ] screenshots regenerated if a surface changed
[ ] docs updated for any new environment variable
[ ] no secrets staged              (git diff --cached | grep -i "sk-\|oc_sk\|password=")
```

## Repository layout on GitHub

```
README.md            product overview, quick start, screenshot gallery
docs/                architecture, API, security, deployment, providers,
                     images, messaging, testing, demo, screenshots
backend/             FastAPI app, models, services, workers, alembic, tests
frontend/            Next.js app, components, lib, e2e, unit tests
infra/               database bootstrap SQL
scripts/             local stack bootstrap, diagram backfill, re-indexing
tests/load/          k6 profile
docker-compose.yml   api, worker, web, postgres, redis
```
