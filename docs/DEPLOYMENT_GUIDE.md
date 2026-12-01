# Deployment Guide

AstroGuard does not configure a live cloud deployment target. Use one of the
following local/container options and replace public values with approved
production URLs.

## Container prerequisites

- Docker with a running Linux-engine daemon
- Explicit public frontend and backend origins
- An external PostgreSQL database for production
- Provider credentials stored in a secret manager

## Compose

```powershell
docker compose config
docker compose up --build
```

The compose file provides local development services only. It uses the backend
SQLite default and does not provide PostgreSQL, TLS, authentication, backups,
monitoring or distributed streaming.

## Environment

Backend:

- `APP_ENV`
- `APP_NAME`
- `API_V1_PREFIX`
- `CORS_ALLOWED_ORIGINS`
- `DATABASE_URL`
- Provider and streaming variables documented by the secure settings module

Frontend:

- `NEXT_PUBLIC_ASTROGUARD_API_BASE_URL`

Never place secrets in `NEXT_PUBLIC_*` variables.

## Production placement

Deploy the frontend and backend behind TLS. Restrict CORS to the exact frontend
origin, configure PostgreSQL with least-privilege credentials, and keep provider
secrets outside source control.
