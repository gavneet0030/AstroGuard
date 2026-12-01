# Operations Guide

## Startup

1. Start PostgreSQL or use a disposable SQLite database for local research.
2. Start the FastAPI backend.
3. Verify `/health` and `/ready`.
4. Start the Next.js frontend.
5. Verify the dashboard and space routes.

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

There is no production alerting implementation in this repository. A deployment
must monitor process liveness, database readiness, provider freshness, HTTP error
rates and resource usage.
