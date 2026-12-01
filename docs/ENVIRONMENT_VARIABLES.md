# Environment Variable Reference

## Backend

| Variable | Default | Secret? | Purpose |
|---|---:|---|---|
| `APP_NAME` | `AstroGuard API` | No | Application name |
| `APP_ENV` | `development` | No | Environment label |
| `API_V1_PREFIX` | `/api/v1` | No | API route prefix |
| `CORS_ALLOWED_ORIGINS` | Empty/localhost | No | Preferred CORS allow-list |
| `CORS_ORIGINS` | Empty | No | Legacy CORS compatibility |
| `DATABASE_URL` | SQLite local default | Yes if remote | SQLAlchemy database URL |
| `NASA_API_KEY` | Empty | Yes | Optional provider credential |
| `NOAA_API_KEY` | Empty | Yes | Optional provider credential |
| `JWT_SECRET` | Empty | Yes | Reserved authentication secret |

Use a secret manager for production. Never commit real values.

## Frontend

| Variable | Default | Purpose |
|---|---:|---|
| `NEXT_PUBLIC_ASTROGUARD_API_BASE_URL` | `http://127.0.0.1:8000` | Preferred public API origin |
| `NEXT_PUBLIC_API_BASE_URL` | Empty | Compatibility fallback |
| `NEXT_PUBLIC_HEALTH_POLL_INTERVAL` | `30000` ms | Health polling interval |

Every `NEXT_PUBLIC_*` value is shipped to browsers and must contain public data
only.
