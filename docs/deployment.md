# EvidentAPI — Vercel Serverless Deployment Guide

This guide covers deploying EvidentAPI's **React/Vite frontend** and **FastAPI serverless backend** on **Vercel** with an external managed PostgreSQL database (Neon, Supabase, or RDS) and optional managed Redis (Upstash).

---

## 1. Architecture & Serverless Limitations

EvidentAPI's control plane API and static frontend run cleanly on Vercel, while continuous background workers and probe agents have specific serverless constraints:

| Component | Vercel Serverless Behavior | Production Recommendation |
|---|---|---|
| **Frontend (`frontend/`)** | Built via `npm run build` into `frontend/dist` and served by Vercel CDN with SPA fallback (`vercel.json`). | Ready on Vercel. |
| **FastAPI API (`api/index.py`)** | Runs as a Python ASGI serverless function (`maxDuration: 30s`). Uses `NullPool` (`DB_USE_NULL_POOL=true` auto-set when `VERCEL=1`) to avoid exhausting DB `max_connections`. | Ready on Vercel with managed PostgreSQL (e.g. Neon pooled URL). |
| **Periodic Tasks (`api/cron.py`)** | Replaces Celery Beat/Workers for bounded maintenance ticks (`recover_expired_leases`, `schedule_due_monitors`, `process_pending_outbox_events`, `deliver_pending_alert_events`) via `GET /api/cron` authenticated by `CRON_SECRET`. | Vercel Hobby allows daily crons (`0 0 * * *` in `vercel.json`); Vercel Pro supports `* * * * *`, or trigger `/api/cron` every minute from GitHub Actions / Upstash QStash. |
| **Rate Limiting (`REDIS_URL`)** | Uses `redis://` / `rediss://` (e.g. Upstash Redis) for distributed fixed-window limits and fails closed (`503`) if Redis is unreachable. If no Redis is provisioned, set `REDIS_URL=memory://` for per-instance fallback. | Use Upstash Redis (`rediss://...`) in production for cross-instance rate limiting. |
| **Probe Agents (`backend/agents/`)** | Independent long-running HTTPX probe workers must **not** run inside Vercel functions. | Deploy `backend/agents/agent.py` on a lightweight container/VM (Fly.io, Railway, Render, EC2) communicating with `/api/v1/agents/*` over HTTPS. |
| **Database Migrations (`alembic`)** | Never run DDL migrations inside serverless request handlers. | Run `alembic upgrade head` from CI/CD or locally against the target PostgreSQL database before deploying. |

---

## 2. Required Vercel Environment Variables

Configure these in **Vercel Project Settings → Environment Variables**:

| Variable | Required | Example / Notes |
|---|---|---|
| `APP_ENV` | Yes | `production` |
| `APP_SECRET_KEY` | Yes | Output of `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `ENCRYPTION_KEY` | Yes | 32-byte base64 key: `python -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"` |
| `ENCRYPTION_KEY_ID` | Optional | `v1` (default) |
| `DATABASE_URL` | Yes | Supabase Pooler (`postgresql://postgres.<ref>:[YOUR-DATABASE-PASSWORD]@...pooler.supabase.com:6543/postgres`) or Neon/RDS URL; SSL and `asyncpg` statement-cache settings are normalized automatically |
| `REDIS_URL` | Yes | Upstash `rediss://default:<token>@<host>:<port>` or `memory://` (per-instance fallback only) |
| `FRONTEND_URL` | Yes | `https://your-project.vercel.app` (or custom domain) |
| `ADDITIONAL_CORS_ORIGINS` | Optional | Comma-separated extra origins if needed |
| `COOKIE_SECURE` | Yes | `true` (mandatory over HTTPS) |
| `CRON_SECRET` | Yes | Random secret used by Vercel Cron (`Authorization: Bearer <CRON_SECRET>`) |
| `PROBE_REGION` | Optional | `us-east` / `local` |

---

## 3. Database Migration & Deployment Steps

1. **Provision PostgreSQL 16 (e.g. Supabase)** and run Alembic migrations from your terminal or CI:
   - When using **Supabase Transaction Pooler** (`*.pooler.supabase.com:6543`), EvidentAPI automatically enforces `ssl="require"`, `NullPool`, and disables `asyncpg` / `psycopg` prepared-statement caching (`statement_cache_size=0`, `prepare_threshold=None`) so Supavisor transaction pooling works without `DuplicatePreparedStatementError`.
   - Use Supabase's direct/session connection (`:5432`) if preferred for running Alembic DDL migrations, or run directly against the pooler URL:
   ```bash
   cd backend
   DATABASE_URL="postgresql://postgres.<ref>:[YOUR-DATABASE-PASSWORD]@aws-1-ap-northeast-1.pooler.supabase.com:6543/postgres" \
   APP_SECRET_KEY="..." ENCRYPTION_KEY="..." REDIS_URL="memory://" \
   alembic upgrade head
   ```
2. **Configure Vercel:**
   - Import the repository in Vercel (framework preset: **Other** — `vercel.json` handles `buildCommand`, `outputDirectory`, `rewrites`, and `crons`).
   - Add the environment variables above.
3. **Deploy:**
   - Trigger a Vercel deployment (`git push` or `vercel --prod`).
   - Verify liveness at `GET https://<your-domain>/api/v1/health` and DB/Redis readiness at `GET https://<your-domain>/api/v1/health/ready`.
4. **Provision & Start External Probe Agents (for live monitoring):**
   - On an operator machine with `DATABASE_URL` configured (never on the agent host itself), provision a `ProbeAgent` record and copy the one-time `AGENT_TOKEN`:
     ```bash
     cd backend
     python -m scripts.provision_agent --name "probe-us-east-1" --region "local"
     ```
   - On the external probe agent host (VPS or container with only `httpx` installed via `backend/agents/requirements.in`), set only agent environment variables — never `DATABASE_URL`, `APP_SECRET_KEY`, or `ENCRYPTION_KEY`:
     - `AGENT_API_URL=https://<your-domain>` (or `http://127.0.0.1:8000` with `AGENT_ALLOW_INSECURE_HTTP=1` for local development)
     - `AGENT_TOKEN=<agent_id>.<secret>`
     - Optional: `AGENT_POLL_INTERVAL_SECONDS=5.0`, `AGENT_MAX_JOBS=10`, `AGENT_LEASE_SECONDS=60`, `AGENT_MAX_RETRIES=3`
   - Start the standalone agent from `backend/`:
     ```bash
     python -m agents.agent
     ```
