# Architecture Decisions (Phase 0 review)

Approved decisions applied to the scaffold. The README remains the product source of truth;
where it differs from this file, this file is newer.

| # | Decision | Where it lives |
|---|---|---|
| 1 | Python 3.14 | `backend/Dockerfile`, `backend/pyproject.toml`, lockfiles targeted at 3.14 |
| 2 | Vite 7, React 19, Tailwind CSS 4, exact versions | `frontend/package.json`, `package-lock.json`, `.npmrc` |
| 3 | Inter for headings and body (JetBrains Mono kept for metrics, README 26.5) | `frontend/src/index.css` |
| 4 | Fonts self-hosted via `@fontsource-variable/*` | `frontend/src/main.tsx` |
| 5 | React Router (`react-router` 8.x, declarative `BrowserRouter`, no routes yet) | `frontend/src/main.tsx` |
| 6 | TanStack Query v5 (`QueryClientProvider`, no queries yet) | `frontend/src/main.tsx` |
| 7 | Email stays behind an abstract sender; SMTP first. No provider settings yet | `backend/app/services/alert_service.py` |
| 8 | GitHub Actions added once the first real tests exist | not created yet |
| 9 | Same-origin through Caddy; no CORS config unless a real cross-origin need appears | `infrastructure/Caddyfile`, Vite dev proxy |
| 10 | CSRF protection implemented with cookie auth | Phase 1 (auth) |
| 11 | Pinned dependencies and lockfiles | `backend/requirements*.in/.txt` (hashed), `frontend/package-lock.json` |
| 12 | Caddy SPA fallback before client routes | `frontend/Caddyfile` |
| 13 | Migrations via a dedicated command, never on API start | `migrate` service (profile `tools`), `alembic upgrade head` |
| 14 | Product name: EvidentAPI | everywhere |

## Decisions finalized before Phase 1

| # | Decision | Detail |
|---|---|---|
| 15 | Service layer and sessions | Async in API, sync in Celery, pure logic in `app/domain/`, entrypoint owns the transaction. `docs/architecture.md` section 2 |
| 16 | Probe agents: authenticated HTTPS only | No PostgreSQL or public Redis access; pull-based leasing; API enforces agent auth and validates payloads. Section 3 |
| 17 | Result ingestion via transactional outbox | Check, job completion and outbox event commit atomically; worker processes idempotently. Section 4 |
| 18 | SMTP stays abstract | Until the alerts phase |
| 19 | CI | GitHub Actions added once initial automated tests exist |
| 20 | Image pinning | Floating tags in development; digest pinning is a production-hardening task (`docs/security.md`) |
| 21 | Connection pools | Settings and budget in `docs/architecture.md`; `max_connections=100` set explicitly |
| 22 | Agent dependencies | Separate dependency set when agent implementation begins |
| 24 | Rate limiting | Redis-based limits for registration and login in Module 1.2b; `fakeredis` added as a dev dependency with that module |
| 25 | Email verification / password reset | Deferred to the SMTP/alerts phase; accounts are tracked as unverified |
| 26 | Last-owner protection | Enforced in the service layer and at the database level (Module 1.3) |
| 27 | SSRF | Strict URL validation in Phase 1; no monitor execution until the full guard exists (Phase 2) |
| 23 | Redis role | No longer in the check-execution path; wake-up and Celery transport only (supersedes README 7.1/10) |

## Database sessions: async API, sync Celery

- FastAPI handlers use **async** SQLAlchemy sessions (`app/db/session.py`, driver `asyncpg`,
  dependency `app/db/dependencies.get_db_session`).
- Standard Celery tasks use **sync** sessions (`app/db/sync_session.py`, driver `psycopg` 3,
  context manager `sync_session()`).
- One database and one set of models (`app/db/base.Base`). Only the driver differs.
- A single `DATABASE_URL` (asyncpg) is configured; `Settings.sync_database_url` derives the
  psycopg URL so the two cannot drift.
- Lifecycle: one session per request / per task invocation, always closed, explicit commit,
  rollback when the block exits uncommitted. Engines are created lazily so a pool is never
  inherited across Celery's prefork `fork()`. Sessions are never shared between the two worlds.

## Dependency management

- Backend: edit `requirements.in` / `requirements-dev.in`, then regenerate with
  `uv pip compile ... --python-version 3.14 --universal --generate-hashes`
  (exact commands are in each `.in` file). Install with
  `pip install --require-hashes -r requirements.txt` (the Dockerfile does this).
  `requirements-dev.txt` contains runtime plus dev tools, pinned identically.
- Frontend: exact versions in `package.json` (`save-exact`), `npm ci` in CI and Docker.
  `engine-strict` enforces Node >= 22.22 (required by `react-router` 8).

## Migrations

Run explicitly, once per deploy, before starting new application containers:

```bash
docker compose --env-file ../.env --profile tools run --rm migrate   # from infrastructure/
alembic upgrade head                                                 # local, from backend/
```
