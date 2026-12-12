# API

All API routes are mounted under `/api/v1`. Mutating browser endpoints require `Origin` validation and a session-bound `X-CSRF-Token` header matching the `evident_csrf` cookie.

## Health & Authentication
- `GET /api/v1/health` — liveness check
- `POST /api/v1/auth/register` — register user, create session cookies (`evident_session`, `evident_csrf`)
- `POST /api/v1/auth/login` — authenticate user, create session cookies
- `POST /api/v1/auth/logout` — revoke session, clear cookies
- `GET /api/v1/auth/me` — current authenticated user

## Teams & RBAC
- `POST /api/v1/teams`, `GET /api/v1/teams`, `GET /api/v1/teams/{team_id}`
- `GET /api/v1/teams/{team_id}/members`, `POST /api/v1/teams/{team_id}/members`
- `PATCH /api/v1/teams/{team_id}/members/{user_id}`, `DELETE /api/v1/teams/{team_id}/members/{user_id}`

## Monitors
- `POST /api/v1/teams/{team_id}/monitors`, `GET /api/v1/teams/{team_id}/monitors`
- `GET /api/v1/teams/{team_id}/monitors/{monitor_id}`, `PATCH /api/v1/teams/{team_id}/monitors/{monitor_id}`
- `POST /api/v1/teams/{team_id}/monitors/{monitor_id}/deactivate`

## Probe Agents (Bearer Token Auth)
- `POST /api/v1/agent/jobs/lease` — region-scoped job lease (`FOR UPDATE SKIP LOCKED`)
- `POST /api/v1/agent/jobs/{job_id}/result` — idempotent transactional check + outbox ingestion
- `POST /api/v1/agent/heartbeat` — agent liveness update

## Incidents, Alerts, Maintenance & SLA Reports
- `GET /api/v1/teams/{team_id}/incidents`, `GET /api/v1/teams/{team_id}/incidents/{incident_id}`
- `POST /api/v1/teams/{team_id}/incidents/{incident_id}/acknowledge`
- `GET /api/v1/teams/{team_id}/incidents/{incident_id}/timeline`
- `POST /api/v1/teams/{team_id}/alerts/channels`, `GET /api/v1/teams/{team_id}/alerts/channels`
- `POST /api/v1/teams/{team_id}/alerts/rules`, `GET /api/v1/teams/{team_id}/alerts/rules`
- `GET /api/v1/teams/{team_id}/alerts/deliveries`
- `POST /api/v1/teams/{team_id}/maintenance`, `GET /api/v1/teams/{team_id}/maintenance`
- `POST /api/v1/teams/{team_id}/maintenance/{window_id}/cancel`
- `GET /api/v1/teams/{team_id}/monitors/{monitor_id}/sla`
- `POST /api/v1/teams/{team_id}/monitors/{monitor_id}/reports`, `GET /api/v1/teams/{team_id}/monitors/{monitor_id}/reports`
- `GET /api/v1/teams/{team_id}/reports/{report_id}`, `GET /api/v1/teams/{team_id}/reports/{report_id}/download`
