# Database

Authoritative base schema: README section 9. This file records the **required changes** to that
schema identified while finalizing the architecture, and the migration plan. Nothing here is
implemented yet; tables are created by Alembic migrations in the phase that needs them.

## Conventions

UUID primary keys (`gen_random_uuid()`), `TIMESTAMPTZ` in UTC, explicit constraint names (see
`app/db/base.py`), `CHECK` constraints for enumerated `VARCHAR` columns.

Deletion policy: evidence tables (`checks`, `incidents`, `reports`, `alert_events`) reference
their parents with `ON DELETE RESTRICT`. The API deactivates, never deletes, users, monitors
and teams in the MVP. Retention and pruning are separate, explicit operations.

## Required changes to README 9.2

| Table | Change | Why |
|---|---|---|
| `outbox_events` (new) | `id`, `event_type`, `aggregate_type`, `aggregate_id`, `monitor_id`, `dedupe_key` (UNIQUE), `payload` (JSONB, ids only), `status` (`pending`/`processing`/`processed`/`dead`), `attempts`, `available_at`, `locked_until`, `processed_at`, `last_error`, `created_at`; partial index on `available_at` where status in (`pending`,`processing`) | Transactional outbox (architecture section 4) |
| `checks` | `UNIQUE(probe_job_id)` and `probe_job_id NOT NULL`; index `(monitor_id, checked_at DESC)`; DB-level protection against `UPDATE`/`DELETE` (trigger or revoked privileges for the application role) | Idempotent submission; append-only evidence enforced below the application |
| `incidents` | partial `UNIQUE(monitor_id) WHERE ended_at IS NULL`; add `confirmation_type` (`single_region`/`multi_region`/`insufficient_evidence`), `opened_by_check_id`, `closed_by_check_id` | README 9.2 states one open incident per monitor but defines no constraint; README 11 requires the confirmation type to be distinguishable; traceability to evidence |
| `alert_events` | add `event_type` (`opened`/`resolved`), `next_attempt_at`; `UNIQUE(incident_id, alert_channel_id, event_type)` | Duplicate-notification prevention, retry scheduling, recovery notifications |
| `probe_jobs` | `UNIQUE(monitor_id, region, scheduled_at)`; index `(status, lease_expires_at)`; `CHECK` on `status` (`pending`/`leased`/`completed`/`failed`/`expired`) | Scheduler idempotency; lease recovery |
| `probe_agents` | none required now. Token rotation with an overlap window (previous hash plus expiry) is deferred | Agents pull over HTTPS; credentials hashed (architecture section 3) |
| `monitor_state` (new) | `monitor_id` PK, `status` (`operational`/`degraded`/`down`/`pending`/`unknown`), `consecutive_failures`, `last_check_id`, `last_checked_at`, `status_changed_at`; maintained only by workers | Cheap current-status reads; keeps "unknown is never operational" (README 26.6) |
| `monitors` | `CHECK` interval 60-300 s, timeout bounds, `sla_target` 0-100, method and status-code validity; partial index on `next_run_at` where `active` | README states ranges but no constraints |
| `users` | email stored normalized (lowercase) with a unique constraint | Case-insensitive uniqueness without extensions |
| `auth_sessions` | `UNIQUE(token_hash)`; indexes on `user_id` and `expires_at` | Lookup by hashed token; cleanup |
| `team_members` | `UNIQUE(team_id, user_id)`; `CHECK` role in (`owner`,`admin`,`member`) | Integrity. "At least one owner per team" is enforced in the service layer |
| `teams` | `UNIQUE(slug)` | Stable identifiers |

## Migration plan

| Revision | Phase | Contents |
|---|---|---|
| 0001 | Phase 1 (README Week 1) | `users`, `auth_sessions`, `teams`, `team_members` with the constraints above |
| 0002 | Phase 1 | `monitors` with constraints and indexes |
| 0003 | Phase 2 (Week 2) | `probe_agents`, `probe_jobs`, `checks`, `outbox_events`, `monitor_state` |
| 0004 | Phase 4 (Week 4) | `incidents`, `alert_channels`, `alert_events` |
| 0005 | Phase 5 (Week 5) | `reports` |

Every migration is reviewed before applying (README 22), is reversible where practical, and is
exercised by tests that run `alembic upgrade head` on an empty database.
