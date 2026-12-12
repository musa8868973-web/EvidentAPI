# Security

Authoritative requirements: README section 13.

## Decided so far

- **CORS:** none configured. Browser and API are same-origin via Caddy (and the Vite dev proxy).
  Add explicit, minimal CORS only if a genuine cross-origin requirement is approved.
- **CSRF:** to be implemented together with cookie-based authentication (Phase 1), alongside
  HttpOnly, Secure and SameSite cookie settings.
- **Secrets:** only in the git-ignored `.env`; `.env.example` holds placeholders.
- **Supply chain:** hash-locked Python dependencies and an npm lockfile; Docker installs use
  `--require-hashes` and `npm ci`.

## Probe agent security

Agents authenticate to the central API over HTTPS with a revocable, hashed bearer token and a
per-lease secret; they never reach PostgreSQL or Redis. Details: `docs/architecture.md`
section 3. Agent credentials are supplied through the agent host's environment or secret file,
never source control.

## Production hardening checklist (not done for development)

- **Pin container images by digest.** Development uses floating tags (`postgres:16-alpine`,
  `redis:7-alpine`, `caddy:2-alpine`, `python:3.14-slim`, `node:22-alpine`). Before production,
  replace each with `image@sha256:<digest>` and update digests deliberately (for example via
  Dependabot or Renovate), so a rebuild cannot silently change the base image.
- Run dependency vulnerability scanning in CI (README 13.6).
- Restrict outbound network access for probe execution (README 13.1):
  - Application-layer SSRF guard (`app/monitoring/ssrf_guard.py`) blocks loopback, private,
    link-local, CGNAT, multicast, reserved, metadata IPs, ambiguous IP encodings, and unsafe
    redirects, and pins resolved IPs per hop.
  - Probe agent hosts must also enforce OS/network-level egress firewall rules (e.g., iptables/nftables
    or cloud security groups) denying outbound traffic to `127.0.0.0/8`, `10.0.0.0/8`, `172.16.0.0/12`,
    `192.168.0.0/16`, `169.254.0.0/16`, `100.64.0.0/10`, `::1/128`, `fc00::/7`, and `fe80::/10`,
    allowing only outbound TCP 80/443 (plus DNS to approved resolvers and HTTPS to the control plane).
- Use a database role with least privilege for the application, and a separate role for
  migrations and retention (needed for the append-only protection of `checks`).
