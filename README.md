# API Monitoring SaaS
### Distributed API Monitoring, SLA Evidence & Reliability Reporting Platform

<p align="center">

**Monitor APIs. Detect incidents. Measure uptime. Prove reliability.**

A developer-focused SaaS platform that continuously monitors APIs, maintains historical reliability records, detects confirmed incidents, and generates transparent, evidence-based SLA reports.

</p>

---

## 1. Project Overview

API Monitoring SaaS is a multi-tenant monitoring and reliability reporting platform designed for SaaS companies, API providers, agencies, and businesses that need to demonstrate the reliability of their services.

Traditional uptime monitoring platforms primarily focus on displaying whether a service is online or offline.

This platform goes further.

It aims to provide a reliable monitoring infrastructure that:

- Continuously monitors customer APIs.
- Executes HTTP checks from geographically distributed regions.
- Maintains a historical record of every monitoring check.
- Detects and tracks confirmed service incidents.
- Calculates availability and SLA performance.
- Generates downloadable, evidence-based PDF reports.
- Provides a transparent history of service reliability.

The long-term objective is to become a reliable source of API availability evidence for businesses dealing with enterprise customers, contractual SLAs, and operational compliance requirements.

### Core Philosophy

**Monitoring is the foundation. Evidence is the product.**

AI-powered incident summaries and other intelligent features may be introduced later, but the core value must always come from trustworthy monitoring infrastructure and historical data.

---

## 2. Problem Statement

Businesses frequently promise availability guarantees to their customers.

For example:

- 99.9% monthly uptime.
- 99.95% API availability.
- Defined incident response commitments.
- Service credits when contractual availability targets are missed.

However, demonstrating actual service reliability can be difficult.

Common problems include:

1. Lack of independently distributed monitoring.
2. Incomplete historical uptime records.
3. Difficulty determining the actual duration of incidents.
4. Manual preparation of SLA reports.
5. Disagreements between service providers and enterprise customers.
6. Time-consuming preparation of reliability evidence.

API Monitoring SaaS addresses these problems through continuous monitoring, incident tracking, historical evidence, and automated reporting.

---

## 3. Product Vision

Build a platform where a company can register its APIs, monitor their availability continuously, and generate a professional reliability report whenever required.

### Example User Journey

1. A company creates an account.
2. It creates a team/workspace.
3. It registers an API endpoint.
4. The monitoring engine schedules recurring checks.
5. Probe agents execute HTTP requests.
6. Results are stored in PostgreSQL.
7. The incident engine evaluates failures.
8. Confirmed incidents appear in the dashboard.
9. The platform calculates availability.
10. The company downloads its monthly SLA report.

---

## 4. Target Customers

### Primary Customers

**SaaS Companies**

Companies providing APIs or software services to other businesses.

**API Providers**

Companies whose customers depend on reliable API availability.

**Development Agencies**

Agencies responsible for maintaining websites, applications, and APIs for multiple clients.

**Startups Preparing for Enterprise Sales**

Startups that need organized operational reliability records when responding to enterprise customer questionnaires and security reviews.

### Secondary Customers

- Managed service providers.
- Small cloud infrastructure providers.
- Technology consultancies.
- Businesses with contractual uptime commitments.

---

## 5. Core Features

### MVP — Version 1

| Feature | Description |
|---|---|
| Authentication | User registration and secure login |
| Teams | Multi-tenant team management |
| Monitor Management | Create, update, activate and deactivate monitors |
| HTTP Monitoring | Monitor API endpoints |
| Regional Probes | Execute checks from configured regions |
| Job Scheduling | Schedule recurring monitoring jobs |
| Historical Checks | Store monitoring results |
| Incident Detection | Confirm and track service incidents |
| Uptime Calculation | Calculate availability over reporting periods |
| Dashboard | Display current status and historical performance |
| Email Alerts | Notify users about confirmed incidents |
| Slack Alerts | Send incident notifications to Slack |
| SLA Reports | Generate downloadable PDF reports |
| Billing | Introduce subscription billing |

### Future Features — Version 2+

- Public status pages.
- Advanced API monitoring.
- Multi-step API workflows.
- TLS certificate monitoring.
- TCP connectivity monitoring.
- Team roles and permissions.
- API access and webhooks.
- Zapier integrations.
- Advanced incident analytics.
- Tamper-evident monitoring records.
- LLM-generated incident summaries.
- Enterprise reliability evidence templates.

### Explicitly Out of Scope for MVP

- Native mobile applications.
- Kubernetes infrastructure.
- Microservices architecture.
- Custom-branded reports.
- AI chatbot.
- Large integration marketplace.
- Complex enterprise permission systems.

The MVP should remain focused on monitoring, incident management, and SLA reporting.

---

# 6. Technology Stack

> Decisions made after the initial review are recorded in [`docs/decisions.md`](docs/decisions.md) and take precedence where they differ.

The project will use a Python-based backend with a React frontend.

| Layer | Technology | Responsibility |
|---|---|---|
| Backend | Python | Application development |
| API Framework | FastAPI | REST API |
| Frontend | React 19 (Vite 7) | User interface |
| Frontend Language | TypeScript | Type safety |
| Styling | Tailwind CSS 4 | UI styling |
| Routing | React Router | Client-side routing |
| Server State | TanStack Query | API data fetching and caching |
| Fonts | Self-hosted via @fontsource | Inter, JetBrains Mono |
| Database | PostgreSQL | Persistent storage |
| ORM | SQLAlchemy 2.0 | Database operations (async sessions in FastAPI, sync sessions in Celery) |
| DB Drivers | asyncpg, psycopg 3 | Async API access, sync Celery access |
| Migrations | Alembic | Schema versioning |
| Message Broker | Redis | Background job transport |
| Task Queue | Celery | Background execution |
| Scheduler | Celery Beat initially | Recurring scheduling |
| HTTP Client | HTTPX | API monitoring requests |
| Validation | Pydantic | Data validation |
| Password Security | Argon2id | Password hashing |
| Encryption | Python cryptography | Sensitive data encryption |
| PDF Generation | ReportLab | SLA reports |
| Testing | Pytest | Automated testing |
| Code Quality | Ruff | Linting and formatting |
| Containerization | Docker | Application packaging |
| Deployment | Docker Compose | Initial service orchestration |
| Reverse Proxy | Caddy | HTTPS and routing |
| CI/CD | GitHub Actions | Automated testing |

### Why FastAPI?

Python and FastAPI provide:

- Asynchronous request handling.
- Strong request validation.
- Structured API development.
- Excellent integration with PostgreSQL.
- Mature background-processing libraries.
- Convenient HTTP monitoring through HTTPX.
- A unified ecosystem for reporting and data processing.

The backend will use a modular monolith architecture rather than independently deployed microservices.

---

# 7. System Architecture

## 7.1 High-Level Architecture

The application follows a control-plane and probe-execution architecture.

The control plane manages users, teams, monitors, scheduling, incidents, reports, and monitoring configurations.

Probe agents execute actual monitoring requests and return their results to the control plane.

```mermaid
flowchart TD
    USER[Customer]
    FRONTEND[React + TypeScript Frontend]
    API[FastAPI Control Plane]

    DB[(PostgreSQL)]
    REDIS[(Redis)]

    SCHEDULER[Monitoring Scheduler]
    DISPATCHER[Outbox Relay]
    WORKERS[Celery Workers]
    AGENTS[Regional Probe Agents]

    RESULTS[Result Processing]
    INCIDENTS[Incident Engine]
    UPTIME[Uptime Calculation]

    ALERTS[Alert Service]
    REPORTS[PDF Report Service]

    USER --> FRONTEND
    FRONTEND --> API

    API <--> DB

    SCHEDULER --> DB
    AGENTS -->|HTTPS: lease jobs| API
    AGENTS -->|HTTPS: submit results| API
    API --> RESULTS
    RESULTS -->|check + outbox event, one transaction| DB

    DB --> DISPATCHER
    DISPATCHER --> REDIS
    REDIS --> WORKERS

    WORKERS --> INCIDENTS
    INCIDENTS --> UPTIME

    INCIDENTS --> ALERTS
    UPTIME --> REPORTS

    ALERTS --> DB
    REPORTS --> DB
```

## 7.2 Component Responsibilities

### 1. Frontend

Responsible for:

- Authentication interfaces.
- Team/workspace management.
- Monitor creation and configuration.
- Current service status.
- Historical response-time graphs.
- Incident history.
- SLA report downloads.

### 2. FastAPI Backend

Responsible for:

- Authentication and authorization.
- User management.
- Team management.
- Monitor CRUD.
- Request validation.
- Database interaction.
- Report retrieval.
- Dashboard APIs.

### 3. PostgreSQL

The primary source of truth.

Stores:

- Users.
- Teams.
- Team memberships.
- Monitors.
- Probe agents.
- Monitoring jobs.
- Check results.
- Incidents.
- Alert configurations.
- Alert events.
- Generated reports.

### 4. Redis

Acts as the background-task message broker.

It is not the authoritative storage for monitoring history.

### 5. Scheduler

Responsible for:

- Finding monitors that are due for execution.
- Creating monitoring jobs.
- Preventing duplicate scheduling.
- Dispatching jobs.
- Updating future execution schedules.

### 6. Probe Agents

Independent monitoring processes responsible for:

- Receiving authenticated monitoring jobs.
- Executing HTTP requests.
- Recording response status and latency.
- Returning results to the control plane.
- Reporting their operational health.

Agents communicate with the control plane using authenticated outbound HTTPS communication.

Redis must not be publicly exposed to regional agents.

### 7. Incident Engine

Responsible for:

- Evaluating failed checks.
- Applying retry policies.
- Evaluating regional confirmation.
- Opening incidents.
- Detecting recovery.
- Closing incidents.
- Preventing duplicate incident creation.

### 8. Alert Service

Responsible for:

- Email notifications.
- Slack notifications.
- Delivery tracking.
- Retry handling.
- Duplicate notification prevention.

### 9. Report Service

Responsible for:

- Calculating reporting-period availability.
- Retrieving incident history.
- Evaluating SLA targets.
- Generating PDF reports.
- Maintaining report metadata.

---

# 8. Deployment Architecture

## Initial Budget

Target infrastructure budget: **$0–20/month**.

The initial deployment will use a budget-friendly VPS.

### Initial Deployment

```mermaid
flowchart TB
    INTERNET[Internet]
    CADDY[Caddy Reverse Proxy]

    subgraph VPS["Single VPS"]
        FRONTEND[React Frontend]
        API[FastAPI]
        WORKER[Celery Worker]
        SCHEDULER[Celery Beat]
        REDIS[(Redis)]
        DB[(PostgreSQL)]
        AGENT[Local Probe Agent]
    end

    INTERNET --> CADDY
    CADDY --> FRONTEND
    CADDY --> API

    API --> DB
    SCHEDULER --> DB
    SCHEDULER --> REDIS
    REDIS --> WORKER
    WORKER --> DB
    AGENT -->|HTTPS, authenticated| API
```

This initial setup provides a cost-efficient environment for development and beta testing.

**Important:** A single VPS represents a single monitoring region and a single infrastructure failure domain. It does not provide genuine multi-region redundancy.

### Future Multi-Region Architecture

```mermaid
flowchart TB
    CONTROL[Central Control Plane]
    DB[(Central PostgreSQL)]
    
    CONTROL <--> DB

    CONTROL --> EU[Europe Probe]
    CONTROL --> ASIA[Asia Probe]
    CONTROL --> US[North America Probe]

    EU --> RESULTS[Result Ingestion]
    ASIA --> RESULTS
    US --> RESULTS

    RESULTS --> DB
```

Regional probes will communicate over authenticated outbound HTTPS.

Additional VPS instances will be introduced as the customer base and infrastructure budget grow.

---

# 9. Database Architecture

> Required schema changes identified since this section was written are listed in [`docs/database.md`](docs/database.md).

PostgreSQL is the primary relational database.

We will use UUID primary keys, foreign-key constraints, database indexes, UTC timestamps, and carefully defined deletion policies.

## 9.1 Entity Relationship Diagram

```mermaid
erDiagram

    USERS ||--o{ AUTH_SESSIONS : owns
    USERS ||--o{ TEAM_MEMBERS : joins

    TEAMS ||--o{ TEAM_MEMBERS : contains
    TEAMS ||--o{ MONITORS : owns
    USERS ||--o{ MONITORS : creates

    MONITORS ||--o{ PROBE_JOBS : schedules
    PROBE_AGENTS ||--o{ PROBE_JOBS : executes

    MONITORS ||--o{ CHECKS : produces
    PROBE_AGENTS ||--o{ CHECKS : performs
    PROBE_JOBS ||--o| CHECKS : records

    MONITORS ||--o{ INCIDENTS : generates

    TEAMS ||--o{ ALERT_CHANNELS : configures

    INCIDENTS ||--o{ ALERT_EVENTS : triggers
    ALERT_CHANNELS ||--o{ ALERT_EVENTS : receives

    MONITORS ||--o{ REPORTS : generates
```

## 9.2 Database Tables

### users

Stores customer accounts.

| Column | Type | Description |
|---|---|---|
| id | UUID | Primary key |
| email | VARCHAR(255) | Unique email |
| password_hash | VARCHAR(255) | Argon2id hash |
| is_active | BOOLEAN | Account status |
| created_at | TIMESTAMPTZ | Registration time |

### auth_sessions

Stores hashed authentication session tokens.

| Column | Type |
|---|---|
| id | UUID |
| user_id | UUID |
| token_hash | BYTEA |
| expires_at | TIMESTAMPTZ |
| revoked_at | TIMESTAMPTZ |
| created_at | TIMESTAMPTZ |

### teams

Stores customer organizations/workspaces.

| Column | Type |
|---|---|
| id | UUID |
| name | VARCHAR(150) |
| slug | VARCHAR(100) |
| created_at | TIMESTAMPTZ |

### team_members

Connects users with teams.

| Column | Type |
|---|---|
| id | UUID |
| team_id | UUID |
| user_id | UUID |
| role | VARCHAR(20) |
| created_at | TIMESTAMPTZ |

Initial roles:

- owner
- admin
- member

### monitors

Stores monitoring configurations.

| Column | Type | Description |
|---|---|---|
| id | UUID | Primary key |
| team_id | UUID | Owning team |
| created_by | UUID | Creator |
| name | VARCHAR(150) | Monitor name |
| url | TEXT | Target endpoint |
| method | VARCHAR(10) | HTTP method |
| request_config_ciphertext | BYTEA | Encrypted request configuration |
| expected_status_codes | SMALLINT[] | Expected status codes |
| interval_seconds | INTEGER | Monitoring interval |
| timeout_ms | INTEGER | Request timeout |
| sla_target | NUMERIC(5,2) | SLA percentage |
| active | BOOLEAN | Monitor status |
| next_run_at | TIMESTAMPTZ | Next scheduled execution |
| created_at | TIMESTAMPTZ | Creation time |
| updated_at | TIMESTAMPTZ | Last update |

Initial monitoring interval: 60–300 seconds.

### probe_agents

Stores registered monitoring agents.

| Column | Type |
|---|---|
| id | UUID |
| name | VARCHAR(100) |
| region | VARCHAR(50) |
| token_hash | BYTEA |
| active | BOOLEAN |
| last_seen_at | TIMESTAMPTZ |
| created_at | TIMESTAMPTZ |

### probe_jobs

Tracks scheduled monitoring jobs.

| Column | Type |
|---|---|
| id | UUID |
| monitor_id | UUID |
| region | VARCHAR(50) |
| agent_id | UUID |
| scheduled_at | TIMESTAMPTZ |
| status | VARCHAR(20) |
| attempts | INTEGER |
| lease_expires_at | TIMESTAMPTZ |
| lease_token_hash | BYTEA |
| created_at | TIMESTAMPTZ |
| completed_at | TIMESTAMPTZ |

### checks

Stores historical monitoring results.

| Column | Type |
|---|---|
| id | UUID |
| monitor_id | UUID |
| probe_job_id | UUID |
| agent_id | UUID |
| region | VARCHAR(50) |
| checked_at | TIMESTAMPTZ |
| received_at | TIMESTAMPTZ |
| status_code | SMALLINT |
| response_ms | INTEGER |
| success | BOOLEAN |
| error_code | VARCHAR(80) |
| error_message | VARCHAR(500) |

Checks are intended to be append-only at the application level.

### incidents

Stores confirmed downtime events.

| Column | Type |
|---|---|
| id | UUID |
| monitor_id | UUID |
| started_at | TIMESTAMPTZ |
| ended_at | TIMESTAMPTZ |
| reason | VARCHAR(500) |
| confirmed_regions | TEXT[] |
| created_at | TIMESTAMPTZ |

An open incident has `ended_at = NULL`.

Only one open incident per monitor is permitted.

### alert_channels

Stores notification configurations.

| Column | Type |
|---|---|
| id | UUID |
| team_id | UUID |
| type | VARCHAR(30) |
| config_ciphertext | BYTEA |
| active | BOOLEAN |
| created_at | TIMESTAMPTZ |

Supported initial types:

- email
- slack

### alert_events

Tracks notification delivery.

| Column | Type |
|---|---|
| id | UUID |
| incident_id | UUID |
| alert_channel_id | UUID |
| status | VARCHAR(20) |
| attempts | INTEGER |
| sent_at | TIMESTAMPTZ |
| last_error | VARCHAR(500) |
| created_at | TIMESTAMPTZ |

### reports

Stores generated SLA report metadata.

| Column | Type |
|---|---|
| id | UUID |
| monitor_id | UUID |
| period_start | TIMESTAMPTZ |
| period_end | TIMESTAMPTZ |
| uptime_pct | NUMERIC(6,3) |
| sla_target_snapshot | NUMERIC(5,2) |
| sla_met | BOOLEAN |
| incident_count | INTEGER |
| pdf_path | TEXT |
| generated_at | TIMESTAMPTZ |

The original SLA target must be preserved in each report so that historical reports remain consistent if the monitor's target changes later.

---

# 10. Monitoring Lifecycle

The monitoring lifecycle is one of the most important components.

```mermaid
sequenceDiagram
    participant S as Scheduler
    participant DB as PostgreSQL
    participant P as Probe Agent
    participant A as FastAPI
    participant W as Worker

    S->>DB: Find due monitors, create probe jobs
    P->>A: Lease jobs (HTTPS, agent token)
    A->>DB: Lease job
    P->>P: Execute HTTP check
    P->>A: Submit result (HTTPS)
    A->>DB: Persist check + outbox event (one transaction)
    W->>DB: Claim outbox event
    W->>DB: Evaluate incident state, record alert events
    W->>DB: Mark event processed
```

> Updated by decisions 16, 17 and 23 (`docs/decisions.md`): agents are pull-based over HTTPS,
> never touch PostgreSQL or Redis, and results are processed through a transactional outbox.
> See `docs/architecture.md`.

### Job Execution Principles

- Jobs must have unique identifiers.
- Duplicate deliveries must be handled safely.
- Workers must use timeouts.
- Failed jobs must have retry limits.
- Expired leases must be recoverable.
- Monitoring results must be persisted.
- Results must not be silently overwritten.

### Job Delivery Model

PostgreSQL is the source of truth for job records.

Redis is used for task transport.

We will implement transactional job creation and reliable dispatch so that a process failure between database commits and Redis publishing does not permanently lose monitoring work.

---

# 11. Incident Detection

A failed HTTP request does not automatically mean an API is experiencing downtime.

Temporary network problems, DNS failures, or regional connectivity issues may produce false alarms.

Therefore, the incident engine will use a confirmation policy.

### Initial Incident Logic

1. A monitoring check fails.
2. The system evaluates the failure.
3. A retry is scheduled.
4. Regional results are collected where available.
5. The configured confirmation policy is evaluated.
6. A confirmed incident is opened.
7. Notifications are dispatched.
8. Recovery is evaluated through subsequent checks.
9. The incident is closed after confirmed recovery.

### Important Design Rule

The initial deployment has one region.

A genuine regional quorum will only be enabled when multiple independently deployed probe agents are available.

The platform must clearly distinguish:

- Single-region confirmation.
- Multi-region confirmation.
- Insufficient monitoring evidence.

---

# 12. Uptime and SLA Calculation

Availability must be calculated transparently.

A basic availability formula is:

\[
Availability(\%) =
\frac{Successful\ eligible\ intervals}
{Total\ eligible\ intervals}
\times 100
\]

For example:

If 99,900 out of 100,000 eligible monitoring intervals are successful:

\[
Availability = 99.9\%
\]

### SLA Evaluation

An SLA report should include:

- Reporting period.
- SLA target.
- Measured uptime.
- Monitoring coverage.
- Total confirmed incidents.
- Incident start and end timestamps.
- Incident durations.
- Total confirmed downtime.
- SLA met/missed status.
- Methodology and limitations.

### Critical Calculation Rules

1. Missing monitoring results must not automatically count as successful.
2. Monitoring coverage must be disclosed.
3. Reporting periods must use consistent timezone boundaries.
4. SLA calculations must use a documented methodology.
5. Contractual exclusions must not be assumed.
6. The SLA target used at report generation must be preserved.

Measured uptime and contractual SLA compliance are related but not necessarily identical.

---

# 13. Security Architecture

Security is a foundational requirement.

The platform makes outbound HTTP requests to customer-provided URLs, stores credentials, and maintains historical reliability records.

## 13.1 SSRF Protection

Every customer-provided URL must be validated before a monitoring request is executed.

Required controls:

- Only HTTP and HTTPS schemes.
- Reject localhost.
- Reject private IPv4 and IPv6 destinations.
- Reject loopback and link-local addresses.
- Block cloud metadata services.
- Validate all DNS-resolved addresses.
- Protect against DNS rebinding.
- Validate every redirect destination.
- Limit redirects.
- Apply request timeouts.
- Limit response size.
- Restrict outbound network access.
- Prevent unsafe access through proxy configuration.

The application must validate the actual connection destination, not just the original hostname.

## 13.2 Authentication

- Argon2id password hashing.
- Secure random session tokens.
- Hashed session-token storage.
- HttpOnly cookies.
- Secure cookies in production.
- SameSite cookie policy.
- CSRF protection.
- Session expiration.
- Session revocation.

## 13.3 Authorization

All customer data must be isolated by team.

Every monitor, incident, report, and alert operation must verify team membership and the required role.

Frontend restrictions are not sufficient.

Authorization must be enforced by the backend.

## 13.4 Encryption

Use authenticated encryption such as AES-256-GCM.

Encrypt:

- API authorization headers.
- Sensitive request headers.
- Sensitive request bodies.
- Slack webhook credentials.
- Email integration secrets.

Encryption keys must be stored outside the database.

Support encryption key versioning and future key rotation.

## 13.5 Historical Evidence Integrity

Historical checks should not be editable through ordinary application operations.

Future integrity enhancements may include:

- Hash chaining.
- Signed report manifests.
- External timestamping.
- Immutable backup storage.
- Independent regional agent attestations.

The platform must not claim independent audit certification or SOC 2 compliance without the relevant independent assessment.

## 13.6 Additional Security Controls

- HTTPS everywhere.
- Environment-based secrets.
- Input validation.
- Rate limiting.
- Database least privilege.
- Dependency vulnerability scanning.
- Structured audit logging.
- Regular database backups.
- Secure file access for generated reports.

---

# 14. API Design

All backend endpoints will use the `/api/v1` prefix.

### Authentication

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/v1/auth/register` | Register user |
| POST | `/api/v1/auth/login` | Login |
| POST | `/api/v1/auth/logout` | Logout |
| GET | `/api/v1/auth/me` | Current user |

### Teams

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/v1/teams` | Create team |
| GET | `/api/v1/teams` | List teams |
| GET | `/api/v1/teams/{team_id}` | Team details |
| POST | `/api/v1/teams/{team_id}/members` | Add member |
| GET | `/api/v1/teams/{team_id}/members` | List members |

### Monitors

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/v1/teams/{team_id}/monitors` | Create monitor |
| GET | `/api/v1/teams/{team_id}/monitors` | List monitors |
| GET | `/api/v1/monitors/{monitor_id}` | Monitor details |
| PATCH | `/api/v1/monitors/{monitor_id}` | Update monitor |
| DELETE | `/api/v1/monitors/{monitor_id}` | Deactivate monitor |

### Incidents

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/v1/monitors/{monitor_id}/incidents` | Incident history |
| GET | `/api/v1/incidents/{incident_id}` | Incident details |

### Reports

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/v1/monitors/{monitor_id}/reports` | Report history |
| POST | `/api/v1/monitors/{monitor_id}/reports` | Generate report |
| GET | `/api/v1/reports/{report_id}` | Report metadata |
| GET | `/api/v1/reports/{report_id}/download` | Download PDF |

### Health

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/v1/health` | Application health |

Agent-specific endpoints will be documented separately and protected by agent authentication.

---

# 15. Project Folder Structure

```text
api-monitoring-saas/
│
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   │
│   │   ├── core/
│   │   │   ├── config.py
│   │   │   ├── security.py
│   │   │   ├── encryption.py
│   │   │   ├── logging.py
│   │   │   └── exceptions.py
│   │   │
│   │   ├── api/
│   │   │   ├── router.py
│   │   │   └── v1/
│   │   │       ├── auth.py
│   │   │       ├── teams.py
│   │   │       ├── monitors.py
│   │   │       ├── incidents.py
│   │   │       ├── reports.py
│   │   │       └── health.py
│   │   │
│   │   ├── models/
│   │   │   ├── user.py
│   │   │   ├── team.py
│   │   │   ├── monitor.py
│   │   │   ├── check.py
│   │   │   ├── incident.py
│   │   │   ├── alert.py
│   │   │   ├── report.py
│   │   │   └── probe.py
│   │   │
│   │   ├── schemas/
│   │   │   ├── auth.py
│   │   │   ├── team.py
│   │   │   ├── monitor.py
│   │   │   ├── incident.py
│   │   │   └── report.py
│   │   │
│   │   ├── services/
│   │   │   ├── auth_service.py
│   │   │   ├── team_service.py
│   │   │   ├── monitor_service.py
│   │   │   ├── uptime_service.py
│   │   │   ├── incident_service.py
│   │   │   ├── alert_service.py
│   │   │   └── report_service.py
│   │   │
│   │   ├── monitoring/
│   │   │   ├── scheduler.py
│   │   │   ├── dispatcher.py
│   │   │   ├── probe_runner.py
│   │   │   ├── ssrf_guard.py
│   │   │   └── result_processor.py
│   │   │
│   │   ├── workers/
│   │   │   ├── celery_app.py
│   │   │   └── tasks.py
│   │   │
│   │   ├── db/
│   │   │   ├── session.py        # async (FastAPI)
│   │   │   ├── sync_session.py   # sync (Celery)
│   │   │   ├── base.py
│   │   │   └── dependencies.py
│   │   │
│   │   └── utils/
│   │       ├── datetime.py
│   │       └── validators.py
│   │
│   ├── agents/
│   │   ├── agent.py
│   │   ├── client.py
│   │   └── config.py
│   │
│   ├── migrations/
│   │   ├── env.py
│   │   └── versions/
│   │
│   ├── tests/
│   │   ├── test_auth.py
│   │   ├── test_teams.py
│   │   ├── test_monitors.py
│   │   ├── test_scheduler.py
│   │   ├── test_incidents.py
│   │   ├── test_uptime.py
│   │   └── test_ssrf.py
│   │
│   ├── alembic.ini
│   ├── requirements.in / requirements.txt            # runtime, hash-locked
│   ├── requirements-dev.in / requirements-dev.txt    # runtime + dev tools, hash-locked
│   └── Dockerfile
│
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── layouts/
│   │   ├── hooks/
│   │   ├── services/
│   │   ├── types/
│   │   ├── context/
│   │   └── App.tsx
│   ├── package.json / package-lock.json
│   ├── Caddyfile             # SPA fallback for the frontend container
│   └── Dockerfile
│
├── infrastructure/
│   ├── docker-compose.yml
│   ├── Caddyfile
│   └── scripts/
│
├── docs/
│   ├── architecture.md
│   ├── security.md
│   ├── database.md
│   ├── api.md
│   └── decisions.md
│
├── .env.example
├── .gitignore
└── README.md
```

### Architectural Rule

The project will use a modular monolith.

- API routes handle HTTP requests.
- Services implement business logic.
- Models represent database entities.
- Schemas validate input and output.
- Workers execute background tasks.
- Monitoring modules implement monitoring-specific functionality.

Avoid placing all application logic inside route handlers or `main.py`.

---

# 16. Development Roadmap

The initial MVP is planned over six weeks.

## Week 1 — Backend Foundation

- Initialize GitHub repository.
- Configure FastAPI.
- Configure PostgreSQL.
- Integrate SQLAlchemy.
- Configure Alembic.
- Create database migrations.
- Implement authentication.
- Implement team management.
- Implement monitor CRUD.
- Add authorization tests.

**Deliverable:** Functional backend foundation.

## Week 2 — Monitoring Engine

- Configure Redis.
- Configure Celery.
- Implement scheduler.
- Implement monitoring job creation.
- Implement HTTPX monitoring worker.
- Implement SSRF protection.
- Store check results.
- Implement job retry and recovery.

**Deliverable:** Working single-region monitoring engine.

## Week 3 — Dashboard and Alerts

- Build React dashboard.
- Display monitor status.
- Display response times.
- Implement historical graphs.
- Integrate email notifications.
- Integrate Slack notifications.

**Deliverable:** Usable monitoring dashboard.

## Week 4 — Incident Management

- Implement failure confirmation.
- Implement incident creation.
- Implement recovery detection.
- Implement incident history.
- Implement uptime calculation.
- Add automated tests.

**Deliverable:** Functional incident management system.

## Week 5 — SLA Reporting

- Implement reporting-period calculations.
- Generate PDF reports.
- Display incident history in reports.
- Include SLA target and measured uptime.
- Store report metadata.
- Implement secure report downloads.

**Deliverable:** Automated SLA reporting.

## Week 6 — Deployment and Beta Testing

- Dockerize application.
- Configure VPS.
- Configure Caddy and HTTPS.
- Configure backups.
- Review security.
- Test complete monitoring lifecycle.
- Onboard initial beta users.

**Deliverable:** MVP beta deployment.

---

# 17. Testing Strategy

Testing is mandatory for critical components.

### Authentication Tests

- Password hashing.
- Login validation.
- Session expiration.
- Session revocation.
- Unauthorized requests.

### Authorization Tests

- Cross-team access prevention.
- Team role enforcement.
- Unauthorized monitor modification.
- Report access isolation.

### Scheduler Tests

- Due monitor discovery.
- Job creation.
- Duplicate prevention.
- Scheduler recovery.

### Monitoring Tests

- Successful HTTP response.
- Unexpected HTTP status.
- Timeout.
- DNS failure.
- Connection failure.
- Response-size limit.
- SSRF protection.

### Incident Tests

- Initial failure.
- Retry handling.
- Incident confirmation.
- Duplicate incident prevention.
- Recovery confirmation.

### Uptime Tests

- 100% uptime.
- 99.9% uptime.
- Multiple incidents.
- Missing monitoring data.
- Reporting-period boundaries.

### Reporting Tests

- Correct SLA evaluation.
- Correct incident durations.
- Correct PDF generation.
- Historical target preservation.

---

# 18. Deployment and Environment Configuration

The application will use environment variables for configuration.

Example `.env.example`:

```env
APP_ENV=development

APP_SECRET_KEY=replace-with-generated-secret
ENCRYPTION_KEY=replace-with-generated-key

DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/monitoring

REDIS_URL=redis://localhost:6379/0

FRONTEND_URL=http://localhost:5173

COOKIE_SECURE=false

PROBE_REGION=local

# Connection pool budget; see docs/architecture.md
DB_API_POOL_SIZE=5
DB_API_MAX_OVERFLOW=5
DB_WORKER_POOL_SIZE=1
DB_WORKER_MAX_OVERFLOW=1
```

These values are placeholders.

Never commit actual secrets, API keys, passwords, or encryption keys to GitHub.

### Initial Local Development

Backend:

```bash
cd backend

python -m venv venv

# Windows
venv\Scripts\activate

pip install --require-hashes -r requirements-dev.txt

uvicorn app.main:app --reload
```

Frontend:

```bash
cd frontend

npm ci

npm run dev
```

Database migrations:

```bash
cd backend

alembic upgrade head
```

In Docker, migrations are a separate explicit step (they never run on API start):

```bash
cd infrastructure
docker compose --env-file ../.env --profile tools run --rm migrate
```

Run tests (database tests need PostgreSQL; the test database name must end in `_test`):

```bash
cd infrastructure
docker compose -f docker-compose.dev.yml --env-file ../.env up -d   # PostgreSQL + Redis on 127.0.0.1

cd ../backend
export TEST_DATABASE_URL=postgresql+asyncpg://<user>:<password>@127.0.0.1:5432/monitoring_test
pytest                       # without TEST_DATABASE_URL, database tests are skipped
REQUIRE_DB_TESTS=1 pytest    # CI mode: missing database is a failure, not a skip
```

The harness creates and resets the `_test` database itself; see `docs/architecture.md` section 6.

Run code quality checks:

```bash
ruff check .
ruff format --check .
```

---

# 19. Data Retention and Scalability

Monitoring data can grow quickly.

For example, a monitor running every minute generates approximately 43,200 checks per month from a single region.

With 100 monitors and three regions, that becomes approximately 12.96 million checks per month.

Therefore, the data model must account for growth from the beginning.

### Initial Strategy

- PostgreSQL for persistent records.
- Appropriate indexes for time-based queries.
- Retain raw monitoring results according to the initial retention policy.
- Introduce hourly and daily rollups.
- Keep incident and report records independently.
- Introduce partitioning when data volume justifies it.
- Introduce object storage for report files when necessary.

### Future Data Architecture

```mermaid
flowchart TD
    CHECKS[Raw Monitoring Checks]
    HOURLY[Hourly Aggregates]
    DAILY[Daily Aggregates]
    REPORTS[SLA Reports]

    CHECKS --> HOURLY
    HOURLY --> DAILY
    DAILY --> REPORTS
```

Rollups must be reproducible and must not silently replace the underlying evidence.

---

# 20. Pricing Strategy

Initial pricing hypotheses:

| Plan | Proposed Price | Monitors |
|---|---:|---:|
| Free | $0 | 3 |
| Starter | $29/month | To be defined |
| Growth | $59/month | To be defined |
| Business | $99/month | To be defined |

Potential premium features:

- More monitors.
- Additional monitoring regions.
- Longer historical retention.
- SLA PDF reports.
- Advanced alerts.
- Team collaboration.

These prices are hypotheses that require customer validation.

Billing will be integrated after the core monitoring and reporting functionality is stable.

---

# 21. Product Differentiation

The product's differentiation is not simply that it checks whether an API responds.

Its long-term value comes from combining:

1. Distributed monitoring.
2. Historical monitoring records.
3. Confirmed incident tracking.
4. Transparent availability calculations.
5. Automated SLA reports.
6. Evidence integrity mechanisms.

LLMs can summarize incidents, but they cannot replace continuous external monitoring infrastructure or independently collected historical observations.

AI functionality, if introduced, will remain supplementary.

---

# 22. Engineering Principles

All development must follow these principles.

### Code Quality

- Keep modules focused.
- Use meaningful names.
- Follow Python typing conventions.
- Use SQLAlchemy 2.0 patterns.
- Use Pydantic for validation.
- Avoid unnecessary abstraction.
- Document non-obvious design decisions.

### Security

- Never hardcode secrets.
- Enforce authorization server-side.
- Encrypt sensitive configurations.
- Validate user-provided URLs.
- Apply network-level protections.
- Review security-sensitive code manually.
- Never trust monitoring agents without authentication.

### Reliability

- Use explicit timeouts.
- Implement bounded retries.
- Make background processing idempotent.
- Handle duplicate job delivery.
- Use database transactions.
- Preserve historical records.
- Monitor the monitoring infrastructure itself.

### Development Workflow

- Build one module at a time.
- Write tests alongside functionality.
- Review migrations before applying them.
- Document architectural changes.
- Avoid introducing unnecessary features.
- Do not sacrifice security for development speed.

---

# 23. Definition of MVP Success

The MVP will be considered functionally complete when:

- Users can register and authenticate.
- Users can create and manage teams.
- Teams can register API monitors.
- The scheduler creates monitoring jobs reliably.
- Monitoring workers execute HTTP checks.
- Monitoring results are stored historically.
- Confirmed incidents are detected.
- Recovery is tracked.
- Dashboard availability is calculated transparently.
- Email and Slack notifications work.
- Monthly PDF reports are generated.
- Team-level data isolation is enforced.
- Critical security and reliability tests pass.
- The application can be deployed on a VPS.

The initial product will operate with one monitoring region, with a clear upgrade path to distributed probes.

---

# 24. Future Vision

The long-term goal is to evolve this project from an uptime monitoring application into a reliability evidence platform.

Potential future capabilities:

- Distributed monitoring infrastructure.
- Tamper-evident monitoring records.
- Signed SLA reports.
- Advanced incident analysis.
- Public status pages.
- Multi-step API monitoring.
- Enterprise integrations.
- Advanced reporting and compliance evidence workflows.

The platform should grow through validated customer needs rather than speculative features.

---

# 25. License and Project Status

**Project:** API Monitoring SaaS  
**Category:** B2B SaaS / Developer Infrastructure  
**Architecture:** Modular Monolith + Distributed Probe Agents  
**Backend:** Python + FastAPI  
**Database:** PostgreSQL  
**Deployment:** Docker + Budget VPS  
**Initial Target:** Functional MVP in six weeks  
**Project Status:** In Development

License: To be decided before public distribution.

---

<p align="center">

### Monitor with confidence. Report with evidence. Build trust through reliability.

**API Monitoring SaaS**

</p>

---

# 26. Brand Identity & UI Design System

## 26.1 Brand Overview

**Product Name:** EvidentAPI  
**Category:** Enterprise API Monitoring & Reliability Platform  
**Brand Personality:** Professional, Trustworthy, Modern, Precise, Enterprise-Grade.

**Primary Tagline:**

> Reliability. Backed by Evidence.

**Secondary Tagline:**

> Monitor. Measure. Prove.

The visual identity of EvidentAPI should communicate reliability, transparency, technical excellence, and trust. The interface must feel like a premium enterprise SaaS product rather than a generic monitoring dashboard.

## 26.2 Design Philosophy

The UI should follow these principles:

- Clean and minimal layouts.
- Professional enterprise appearance.
- Clear visual hierarchy.
- Consistent spacing and alignment.
- Readable monitoring metrics and charts.
- Subtle animations and transitions.
- Accessible color contrast.
- Data-focused dashboard components.
- Responsive design across desktop, tablet, and mobile.

Avoid excessive gradients, unnecessary animations, cluttered layouts, cartoon illustrations, and decorative elements that reduce usability.

The overall interface should combine a soft, light workspace with a distinctive dark charcoal-teal navigation system.

## 26.3 Official Color Palette

EvidentAPI will use a **Muted Teal + Charcoal + Soft Neutral** visual identity.

The palette is designed to create a calm, professional, modern, and enterprise-grade user experience.

### Core Design Tokens

| Color Name | CSS Variable | Hex Code | Purpose |
|---|---|---|---|
| Soft Canvas | `--surface-canvas` | `#f4f7f7` | Main application background |
| Off-White Card | `--surface-card` | `#fcfdfd` | Dashboard cards and panels |
| Deep Charcoal Teal | `--surface-nav` | `#0e1a1e` | Main sidebar and navigation |
| Elevated Charcoal | `--surface-nav-elevated` | `#152429` | Elevated sidebar elements |
| Hairline Gray | `--border-hairline` | `#e2e8ea` | Borders, dividers and outlines |
| Primary Ink | `--ink-primary` | `#11181c` | Main headings and primary text |
| Secondary Ink | `--ink-secondary` | `#4b5b62` | Body text and descriptions |
| Muted Ink | `--ink-muted` | `#76878e` | Metadata and secondary labels |
| Primary Teal | `--accent-teal` | `#1d6f72` | Primary buttons and active states |
| Soft Teal | `--accent-teal-soft` | `#e6f3f2` | Highlighted backgrounds and subtle accents |
| Slate Blue | `--accent-slate-blue` | `#3b5b76` | Secondary accents and supporting visuals |
| Operational Green | `--status-ok` | `#1b7a6e` | Successful monitoring states |
| Warning Background | `--status-warn-bg` | `#fdf3dc` | Warning and degraded backgrounds |
| Warning Foreground | `--status-warn-fg` | `#a86b14` | Warning labels and indicators |
| Alert Background | `--status-alert-bg` | `#fde8e6` | Critical incident backgrounds |
| Alert Foreground | `--status-alert-fg` | `#c24136` | Critical incident labels and indicators |

### Color Usage Guidelines

- Soft Canvas should provide the primary application workspace.
- Off-White Cards should distinguish content surfaces from the main background.
- Deep Charcoal Teal should establish the brand identity through navigation.
- Primary Teal should represent important interactions and active states.
- Soft Teal should be used for subtle highlights and selected elements.
- Slate Blue should remain a supporting accent rather than a dominant color.
- Green, Amber, and Red must communicate actual system states.
- Never use status colors only for decoration.
- Maintain sufficient contrast for accessibility.

Do not introduce unrelated dominant colors or replace the established palette without updating the design system.

## 26.4 Application Theme

**Default Theme: Light Mode**

The primary application experience must follow the finalized light-theme dashboard reference.

### Recommended Layout

- Sidebar: Deep Charcoal Teal (`#0e1a1e`).
- Elevated sidebar elements: Charcoal (`#152429`).
- Main workspace: Soft Canvas (`#f4f7f7`).
- Dashboard cards: Off-White (`#fcfdfd`).
- Primary actions: Muted Teal (`#1d6f72`).
- Selected backgrounds: Soft Teal (`#e6f3f2`).
- Main text: Primary Ink (`#11181c`).
- Secondary text: Secondary Ink (`#4b5b62`).
- Muted labels: Muted Ink (`#76878e`).
- Borders: Hairline Gray (`#e2e8ea`).

The interface should feel spacious, clean, and visually balanced.

The sidebar must provide strong contrast against the lighter workspace without making the overall interface feel excessively dark.

An optional full dark mode may be introduced in the future, but the finalized light theme is the initial design priority.

## 26.5 Typography

Use modern, professional, highly readable fonts.

| Element | Font |
|---|---|
| Headings | Inter |
| Body Text | Inter |
| Buttons and Labels | Inter |
| Monitoring Metrics | JetBrains Mono |
| Technical Identifiers | JetBrains Mono |

Typography should maintain consistent font weights, line heights, and hierarchy.

Large headings should be used sparingly. Dashboard metrics must be prominent without overwhelming the interface.

## 26.6 Component Design Guidelines

### Navigation Sidebar

- Deep Charcoal Teal background (`#0e1a1e`).
- White or muted navigation labels.
- Primary Teal active navigation indicator (`#1d6f72`).
- Elevated elements using `#152429`.
- Simple, consistent line icons.
- Clearly separated primary and secondary navigation.
- Consistent icon sizes and navigation spacing.

### Dashboard Cards

- Off-White background (`#fcfdfd`).
- Subtle Hairline Gray borders.
- Consistent corner radius.
- Minimal shadows.
- Clear metric labels and values.
- Subtle teal accents where appropriate.

### Buttons

- Primary: Primary Teal background with white text.
- Secondary: Off-White background with Secondary Ink text and subtle border.
- Destructive: Alert Foreground (`#c24136`) with an appropriate alert treatment.
- Consistent padding, radius, hover, focus, and disabled states.

### Tables

- Off-White surfaces.
- Subtle row separators.
- Clear column headings.
- Consistent alignment for numeric values.
- Primary Ink for important information.
- Muted Ink for secondary metadata.
- Pagination and filtering where necessary.

### Charts and Monitoring Graphs

- Minimal chart styling.
- Primary Teal for main performance lines and important data series.
- Slate Blue for secondary data series where needed.
- Clear axes and readable labels.
- Consistent time ranges.
- Tooltips for detailed values.
- Subtle chart grid lines.
- Avoid unnecessary visual effects.

### Status Indicators

| Status | Background / Color | Meaning |
|---|---|---|
| Operational | `#1b7a6e` | Successful monitoring |
| Degraded | `#fdf3dc` / `#a86b14` | Performance degradation |
| Down | `#fde8e6` / `#c24136` | Failed monitoring or outage |
| Pending | `#76878e` | Waiting for execution |
| Unknown | `#76878e` | Insufficient monitoring data |

Unknown or missing monitoring data must never be displayed as operational.

Status labels should use appropriate text, icons, and background treatments so that meaning is not communicated through color alone.

## 26.7 Dashboard Experience

The main dashboard should prioritize the information engineering teams need immediately:

1. Overall monitored service status.
2. Total active monitors.
3. Measured uptime percentage.
4. Average response time.
5. Active incidents.
6. Recent monitoring activity.
7. API performance trends.
8. Recent incident history.

### Dashboard Layout Direction

- Dark vertical navigation sidebar.
- Light top navigation and search area.
- Clear welcome heading and time-range selector.
- Compact metric cards arranged horizontally on desktop.
- Large API performance graph.
- Dedicated service status panel.
- Recent activity timeline.
- Uptime trend visualization.
- Contextual documentation or onboarding panel.

All displayed metrics must be based on actual backend data. Avoid hardcoded production metrics or misleading status indicators.

## 26.8 SLA Report Visual Identity

Generated PDF reports must follow the same EvidentAPI brand identity.

### Recommended Report Styling

- White or very light neutral background.
- Deep Charcoal Teal headings.
- Primary Teal section accents.
- Soft Teal highlights.
- Professional typography.
- Clearly structured tables.
- Consistent date and time formatting.
- Readable charts.
- Explicit reporting periods.
- Transparent uptime and SLA calculations.
- Incident history and monitoring coverage.

Reports should look suitable for sharing with enterprise customers, management teams, and auditors.

The PDF design must prioritize readability and evidence clarity over decorative elements.

## 26.9 Logo Direction

The EvidentAPI logo should be minimal, geometric, and technology-focused.

### Recommended Concept

- A distinctive geometric letter "E".
- Subtle visual reference to verification or evidence.
- Clean and professional typography.
- Primary Teal (`#1d6f72`) as the main logo accent.
- Deep Charcoal Teal (`#0e1a1e`) for dark logo surfaces and wordmark applications.
- Strong legibility at small sizes.

Avoid generic cloud icons, excessive gradients, heartbeat graphics, and complicated illustrations.

The logo must work on both light and dark backgrounds.

## 26.10 Frontend Implementation Standards

The design system should be implemented consistently across the application.

### Recommended Implementation

- React + TypeScript.
- Tailwind CSS.
- Reusable UI components.
- Centralized color tokens.
- Consistent spacing and typography scales.
- Responsive layouts.
- Accessible interactive components.
- Reusable chart and table components.

### CSS Design Tokens

The following CSS variables are the official source of truth for the EvidentAPI frontend.

```css
:root {
  --surface-canvas: #f4f7f7;
  --surface-card: #fcfdfd;
  --surface-nav: #0e1a1e;
  --surface-nav-elevated: #152429;
  --border-hairline: #e2e8ea;

  --ink-primary: #11181c;
  --ink-secondary: #4b5b62;
  --ink-muted: #76878e;

  --accent-teal: #1d6f72;
  --accent-teal-soft: #e6f3f2;
  --accent-slate-blue: #3b5b76;

  --status-ok: #1b7a6e;
  --status-warn-bg: #fdf3dc;
  --status-warn-fg: #a86b14;
  --status-alert-bg: #fde8e6;
  --status-alert-fg: #c24136;
}
```

All frontend components must reference these centralized tokens instead of repeatedly hardcoding colors.

If additional design tokens become necessary, they should be introduced consistently and documented in the design system.

## 26.11 Final Design Direction

**EvidentAPI = Enterprise Clarity + Technical Precision + Trustworthy Evidence.**

The finalized visual identity is based on:

- Muted Teal.
- Deep Charcoal Teal.
- Soft Neutral Backgrounds.
- Off-White Surfaces.
- Minimal Slate Blue Accents.
- Meaningful Operational Status Colors.

Every screen, dashboard component, notification, and PDF report should reinforce these qualities.

The objective is to create a polished, consistent, enterprise-grade SaaS experience that users can confidently use in professional engineering and business environments.

---
