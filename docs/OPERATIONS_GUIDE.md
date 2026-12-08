# Operations Guide

## Startup

1. For local work, start the Compose PostgreSQL service or use a disposable
   SQLite database.
2. Apply migrations with `python -m alembic upgrade head`.
3. Start the FastAPI backend and verify `/health` and `/ready`.
4. Start the Next.js frontend and check the dashboard routes.
5. Confirm data/provider states are labeled according to actual freshness.

## Health semantics

- `/health` confirms application process liveness only.
- `/ready` confirms database-backed application readiness.
- `/api/v1/system/database/health` confirms database connectivity.
- External provider health routes must be interpreted separately.

## Logging

Startup logging is metadata-only and must not include credentials or database
URLs. Application logs must not record authorization headers, request bodies or
query strings containing secrets.

## Shutdown

Stop the frontend first, then the backend. The backend lifespan performs streaming
runtime shutdown. Do not terminate a migration process midway through an upgrade.

## Monitoring

There is no Prometheus-compatible exporter or production alerting implementation
in this repository. `/health` is liveness; `/ready` checks the database only.
The streaming metrics object is process-local and is not exposed as a scrape
endpoint. A deployment must separately monitor API error/latency rates,
PostgreSQL connectivity and storage, broker delivery/consumer lag, provider
freshness, resource saturation, backup completion and certificate expiry. Set
actionable thresholds and an owner/runbook for each alert before release.
