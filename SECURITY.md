# Security Policy

## Reporting a vulnerability

Do not publish credentials or private reproduction data in a public issue.
Report suspected vulnerabilities privately to the repository owner through
GitHub's private vulnerability-reporting feature when available.

Include affected component, reproduction steps, expected impact and suggested
mitigation. This project is a research prototype and no response-time SLA is
claimed.

## Deployment security status

AstroGuard currently has no production identity provider, login/session
implementation, role enforcement, or CSRF protection. The login route is a
non-operational UI surface. Do not expose the API or frontend to untrusted
networks as an authenticated service.

The repository does not configure a TLS reverse proxy, production certificate
renewal, Prometheus endpoint, alerting policy, distributed message broker, or
verified PostgreSQL backup/restore process. `CORS_ALLOWED_ORIGINS` and API
security headers are not substitutes for those controls. Configure these
externally and verify them before deployment; see the guides under `docs/`.

Never place production secrets in `.env`, source control, container build
arguments, browser-exposed `NEXT_PUBLIC_*` variables, or logs. Rotate any
credential that may have been exposed.
