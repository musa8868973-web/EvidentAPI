# Architecture

Authoritative product design: README sections 7, 8, 10 and 11. Decisions made since the README
was written are in `docs/decisions.md` and **take precedence** where they differ. Planned schema
changes are in `docs/database.md`.

## 1. Runtime topology (initial single VPS)

Caddy (edge, HTTPS) routes `/api/*` to FastAPI and everything else to the frontend container,
which serves the built SPA with `index.html` fallback. Browser and API are same-origin.
PostgreSQL and Redis are reachable only on the internal Docker network. The local probe agent
is just another agent: it talks to the API over HTTPS like any remote agent.

## 2. Service layer and database sessions

Two execution contexts, two session types, one database and one set of models.

| Context | Entry points | Session | Driver | Where the code lives |
|---|---|---|---|---|
| API | FastAPI routes, API-side services | `AsyncSession` | asyncpg | `app/api/`, `app/services/` |
| Worker | Celery tasks, worker-side services | `Session` (sync) | psycopg 3 | `app/workers/` (tasks and `app/workers/services/`) |
| Shared | Pure business calculations | none | none | `app/domain/` |

Rules:

1. Routes and `app/services/*` use `AsyncSession` only. Tasks and worker-side services use the
   synchronous `Session` only.
2. **Async services are never called from Celery tasks** (no `asyncio.run` bridges, no async
   sessions in workers). If both contexts need the same persistence behaviour, each has its own
   small implementation over the shared models; the *decision logic* is shared (rule 3).
3. Anything that is pure calculation (uptime percentage, period boundaries, SLA evaluation,
   incident state-machine transitions, failure-confirmation policy) is a **session-free
   function** in `app/domain/` that takes plain data and returns plain data. It imports neither
   SQLAlchemy nor FastAPI nor Celery, and is the only code shared between the two contexts.
   (README's `uptime_service.py` therefore becomes `app/domain/uptime.py`; created when first
   needed, not before.)
4. **The entrypoint owns the transaction.** A route (via `get_db_session`) or a task (via
   `sync_session()`) opens the session, calls `commit()` exactly once at the end of the unit of
   work, and lets an exception roll back. Services receive the session as a parameter, may
   `flush()`, and never commit, never open sessions and never hold one in module state.
5. Sessions are never shared across requests, tasks, threads or processes. Engines are created
   lazily (never at import time) so a pool is not inherited across Celery's prefork `fork()`.
6. Concurrency-sensitive worker logic takes explicit row or advisory locks (section 4) rather
   than relying on isolation defaults.

Enforcement: `backend/tests/test_architecture.py` parses every import (relative imports are
resolved) and fails if:

- `app/api/**` or `app/services/**` imports `app.db.sync_session` or `app.workers`;
- `app/workers/**` (including `app/workers/services/`) imports `app.db.session`,
  `sqlalchemy.ext.asyncio`, `app.services` or `app.api`;
- `app/domain/**` imports anything except the standard library and `app.domain` (stricter than
  "no SQLAlchemy/FastAPI/Celery": no Pydantic or other third-party code either);
- `agents/**` imports `app.*` (agents deploy independently).

The scanner is itself tested against deliberately broken fixture trees. Limitation: static
imports only; dynamic `importlib` use is not detected.

### Connection budget

PostgreSQL `max_connections` is set explicitly to **100** (`infrastructure/docker-compose.yml`).

```
total = API_PROCESSES x (DB_API_POOL_SIZE + DB_API_MAX_OVERFLOW)
      + WORKER_CONCURRENCY x (DB_WORKER_POOL_SIZE + DB_WORKER_MAX_OVERFLOW)
      + reserved
total must stay <= max_connections
```

| Consumer | Count | Per-consumer max | Subtotal |
|---|---|---|---|
| API (1 uvicorn process, async engine) | 1 | 5 + 5 = 10 | 10 |
| Celery worker (prefork children, sync engine) | 4 | 1 + 1 = 2 | 8 |
| Celery beat | 1 | 0 (publishes tasks only) | 0 |
| Probe agents | n | 0 (HTTPS only, never touch PostgreSQL) | 0 |
| Reserved: migrate, psql, backups, superuser | | | 10 |
| **Total** | | | **28 of 100** |

Raising API processes or `WORKER_CONCURRENCY` requires re-checking the formula. `tests/test_config.py`
asserts the default settings, `.env.example` and `docker-compose.yml` agree and stay within the budget. If PostgreSQL connections become scarce,
introduce PgBouncer rather than raising limits.

## 3. Probe agent communication

Decision: agents communicate with the control plane through **authenticated HTTPS only**.

- No PostgreSQL access from agents; Redis is never exposed beyond the internal network.
- The agent model is **pull-based and outbound-only**: agents lease jobs from the API, execute
  them, and submit results to the API. Redis and Celery are no longer in the check-execution
  path (this supersedes README 7.1/10, where Redis dispatched jobs to agents).
- Jobs live in PostgreSQL (`probe_jobs`) with lease fields. The API leases jobs using
  `SELECT ... FOR UPDATE SKIP LOCKED`; expired leases are recovered by a worker task.
- The central API is the only component that accepts and persists monitoring results.

Planned agent API (documented here, not implemented; separate auth dependency from user auth):

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/v1/agent/jobs/lease` | Lease up to N due jobs for the agent's region |
| POST | `/api/v1/agent/jobs/{job_id}/result` | Submit one result for a leased job |
| POST | `/api/v1/agent/heartbeat` | Report agent health (`last_seen_at`, version) |

Authentication and authorization (enforced by the API, never by the agent):

- `Authorization: Bearer <token>`. Token = agent id + 256-bit random secret. Only a SHA-256 hash
  is stored (`probe_agents.token_hash`); lookup is by agent id, comparison is constant-time.
  The token is shown once at registration and is revocable (`active = false`).
- An agent may only lease jobs for its own region and only submit results for jobs **currently
  leased to it**. Each lease has its own secret (`lease_token_hash`) that must accompany the
  result, so a stolen agent token cannot post results for another agent's jobs.
- Credentials come from the agent's environment or a secret file on the agent host. They are
  never in source control, images, or logs.
- Result payloads are strictly validated (Pydantic, `extra=forbid`): bounded sizes, allowed
  `error_code` values, response time bounds, `checked_at` within a configured clock-skew window
  of server time. The server sets `received_at`; the agent's clock is never trusted for it.
- Job leases contain the decrypted request configuration for that one job (so the agent can
  send authorization headers). It travels only over TLS, is held in agent memory, and is never
  logged. A compromised agent can therefore read the credentials of monitors in its region:
  this is inherent to external probes and is mitigated by revocation, short leases, and
  per-region scoping.
- Independent deployment: the agent is a separate deployable with its own dependency set
  (`agents/requirements.in`, httpx only) created when agent implementation begins. It must not
  import `app.*` control-plane modules. How SSRF validation code is shared with the control
  plane (creation-time checks) is an open Phase 2 decision.

## 4. Monitoring result ingestion (transactional outbox)

```mermaid
sequenceDiagram
    participant P as Probe Agent
    participant A as FastAPI
    participant DB as PostgreSQL
    participant W as Celery Worker
    participant R as Redis

    P->>A: POST result (HTTPS, agent token, lease token)
    A->>A: Authenticate agent, validate payload
    A->>DB: BEGIN: insert check + insert outbox event + complete job
    A->>DB: COMMIT
    A-->>P: 201 (or 200 if duplicate submission)
    A-)R: Best-effort wake-up task (failure ignored)
    Note over W,DB: Beat also triggers a sweep every few seconds
    W->>DB: Claim events (FOR UPDATE SKIP LOCKED, lease)
    W->>DB: Lock monitor row, re-evaluate incident state from persisted checks
    W->>DB: Open/close incident, insert alert_events
    W->>DB: Mark event processed, COMMIT
```

1. The agent submits a result. FastAPI authenticates the agent and validates the payload.
2. In **one transaction** the API inserts the `checks` row, marks the `probe_jobs` row
   completed, and inserts an `outbox_events` row (`check.recorded`). All or nothing.
3. After commit the API makes a best-effort attempt to wake a worker. If Redis or the worker
   is down this is lost harmlessly: the event is already durable in PostgreSQL.
4. Worker tasks claim pending events (`FOR UPDATE SKIP LOCKED`, with a lease so a crashed
   worker's claim expires) either from the wake-up or from the periodic beat sweep.
   **PostgreSQL is the queue; Redis only reduces latency.**
5. Processing is idempotent and order-safe:
   - Duplicate submission: `UNIQUE(checks.probe_job_id)`; an identical re-submission returns the
     existing check, a different payload for the same job returns 409.
   - One event per check: `outbox_events.dedupe_key` is unique (`check.recorded:<check_id>`).
   - The handler locks the monitor row, then **re-derives** state from the persisted `checks`
     ordered by `checked_at`, instead of applying a delta. Replays and out-of-order arrival give
     the same answer.
   - Incident creation is guarded by a partial unique index (one open incident per monitor).
   - Alert creation is guarded by a unique key on (incident, channel, event type).
6. Incident detection and alert processing run only in the worker layer (sync sessions).

Failure modes:

| Failure | Outcome |
|---|---|
| Redis down | Wake-up lost; beat sweep also needs the broker, so events wait in PostgreSQL until Redis returns. No event is lost. |
| Worker down | Events stay `pending`; processed on restart. |
| API crashes before commit | Nothing persisted; the agent retries; lease expiry returns the job. |
| API crashes after commit, before reply | Agent retries; duplicate submission is detected and answered idempotently. |
| Worker crashes mid-event | Transaction rolls back; claim lease expires; event reprocessed. |
| Poison event | After a bounded number of attempts it becomes `dead`, is logged, and surfaces in monitoring of the monitoring system. |

Outbox rows are operational, not evidence: processed rows may be pruned. Evidence lives in
`checks`, `incidents` and `reports` (see `docs/database.md`).

## 5. Migrations

Dedicated one-shot `migrate` command; never run implicitly by `api`, `worker` or `beat`.

## 6. Test infrastructure

- Database tests run against a **real PostgreSQL 16** named by `TEST_DATABASE_URL`
  (`infrastructure/docker-compose.dev.yml`, bound to `127.0.0.1`). As a fail-closed safety guard,
  destructive resets are only permitted when the host is local (`localhost`, `127.0.0.1`, or
  `::1`), the database name is exactly `evidentapi_test`, and `ALLOW_TEST_DB_RESET=1` is set in
  the environment. Otherwise the harness refuses to run. Mocked databases are not used.
- At session start the harness creates the database if missing, **wipes its schema** and runs
  `alembic upgrade head`, so every run exercises the real migration path.
- Each test runs in an outer transaction that is rolled back. Code under test may `commit()`;
  that becomes a SAVEPOINT release, so nothing leaks between tests or becomes visible to other
  connections.
- Fixtures cover both execution contexts: `db_session` (`AsyncSession`, API side),
  `sync_db_session` (`Session`, Celery side), plus `app` / `client` (an ASGI client whose
  database dependency yields the isolated session).
- Test settings are generated per run and never read from `.env`. Without `TEST_DATABASE_URL`
  database tests are skipped locally; with `REQUIRE_DB_TESTS=1` (CI) they fail instead.
- Tests that need real cross-connection behaviour (for example `SKIP LOCKED` in the outbox) will
  use a separate fixture with committed data and explicit cleanup, added with that module.
