# Changelog

## 2026-12-08

- Fixed GitHub Actions backend test setup to migrate its clean SQLite database
  before readiness tests.
- Re-ran all 503 backend tests against a freshly migrated isolated database,
  plus 198 frontend tests and TypeScript checking.
- Verified GitHub Actions run 48073943492 passed backend, frontend, native
  CMake/CTest and security jobs on the published commit.
- Audited release blockers and clarified that authentication, distributed
  streaming, PostgreSQL backup/restore, TLS termination and metrics/alerting
  are not production-complete.
- Added operator guides for authentication, streaming, TLS, monitoring and
  recovery with explicit implementation boundaries.
- Fixed the live orbit catalogue envelope and API paths, added a transparent
  CelesTrak stations fallback, corrected NOAA alert ordering, and added a
  demo startup guide with timestamped fallback captures.

## 2026-12-01

- Verified the Phase 1-10 implementation and live health/integration routes.
- Upgraded Next.js to 15.5.29 and added a patched PostCSS override.
- Revalidated 501 backend tests and 198 frontend tests.
- Added the final phase audit, security review and release report.
- Added API security response headers and regression coverage.
- Added Playwright desktop/mobile browser acceptance.
- Added Dockerfiles, Compose configuration and operations/deployment guides.
- Added native C++20 compiler guardrails and CI native build coverage.
- Revalidated 502 backend tests and 198 frontend tests.
- Revalidated 503 backend tests and 198 frontend tests.
- Verified Docker backend/frontend builds, PostgreSQL migration startup and container health.
- Verified CelesTrak and NOAA public feeds; expanded Playwright to 20 desktop/mobile route checks.
