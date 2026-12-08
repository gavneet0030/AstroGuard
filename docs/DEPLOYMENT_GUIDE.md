# Deployment Guide

AstroGuard does not configure a live cloud deployment target. Use one of the
following local/container options and replace public values with approved
production URLs.

## Container prerequisites

- Docker with a running Linux-engine daemon
- Explicit public frontend and backend origins
- An external PostgreSQL database for production
- Provider credentials stored in a secret manager

## Local Compose

```powershell
Copy-Item .env.example .env
# Set POSTGRES_PASSWORD in the local, ignored .env file before starting.
docker compose config
docker compose up --build
```

The compose file declares PostgreSQL 16, backend and frontend services. It is a
local development stack, not a production topology. Docker Desktop must be
running. Do not reuse its volume as a production database.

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

This repository does not provide production authentication, a distributed
broker, TLS termination, metrics export, alerting, managed secrets, or verified
PostgreSQL backup/restore automation. Do not expose the application as a
production service until those are supplied and validated.

Before any deployment, select an approved identity provider, configure exact
HTTPS CORS origins, terminate TLS at an approved reverse proxy, store secrets
in a secret manager, provision a separate PostgreSQL database with least
privilege, configure backups and test recovery to a separate database, and
define monitoring and rollback procedures. Use placeholders only until the
operator has assigned real hostnames and certificates.
