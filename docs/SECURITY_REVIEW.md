# AstroGuard Security Review

Review date: 2026-12-01

## Scope

This is a practical repository and runtime review. It does not claim an
authorized penetration test. It covers configuration, secret handling,
CORS, input validation, API exposure, database setup, dependencies, logging,
debug settings and local data handling.

## Findings

### Positive controls

- `.env` and environment variants are ignored by Git.
- `.env.example` contains placeholders only.
- Central settings code avoids logging environment values or secret-bearing
  database URLs.
- Startup and health responses use safe metadata.
- CORS origins are configurable and development localhost origins are explicitly
  added.
- `NEXT_PUBLIC_*` configuration is limited to public browser configuration.
- SQLAlchemy and Pydantic are used for database and request-validation layers.
- The UI avoids credential fields and claims operational authentication only
  for a demonstration login state.
- `.gitignore` excludes virtual environments, build output, databases,
  credentials and private key formats.
- A dependency check found no broken Python requirements.

### Dependency finding

`npm audit --omit=dev --audit-level=high` initially found Next.js 15.1.6
dependency-chain advisories: one critical and two high. The dependency is being
upgraded to the patched 15.5.29 line with a PostCSS 8.5.34 override.
The final production audit reports zero vulnerabilities.

### Fresh verification

- Backend `pip-audit`: no known third-party vulnerabilities; the local editable
  AstroGuard package has no published package record and is reported as
  "Dependency not found on PyPI."
- Frontend production `npm audit --omit=dev --audit-level=high`: zero findings.
- API security-header regression test: 5 API tests passed.
- CMake rejects GCC 6.3 and requires GCC 10+, Clang 12+, or supported MSVC.

### Remaining risks

- Authentication and authorization are not production implementations.
- No password, role, permission or token implementation is present. Login is a
  demonstration UI only; protected-route and protected-API guarantees are not
  available.
- CORS is origin allow-listed, but production origin configuration must be
  explicit.
- `/ready` and `/health` are public operational metadata endpoints.
- SQLite is suitable for local/research use, not a production claim.
- External provider responses may introduce third-party availability, freshness
  and trust constraints.
- No production secrets manager, WAF, network policy or hosted database is
  provisioned by this repository.
- Rate limiting and distributed abuse controls are not established.
- File upload handling was not present as a significant repository feature.
- Browser security must be hardened with CSP and hosted deployment controls
  outside the current application.

## Secret scan

Tracked files were checked for `.env`, private-key formats and local database
files. No tracked secret or private key was found in the reviewed baseline.
Actual secret values must never be added to `.env.example` or
`NEXT_PUBLIC_*` variables.
