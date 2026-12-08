# AstroGuard

**Spacecraft Telemetry Intelligence & Mission-Control Research Platform**

AstroGuard is an independent engineering prototype for historical spacecraft
telemetry, anomaly investigation, orbital tracking, space-weather context,
and mission-control visualization.

> AstroGuard is not affiliated with NASA and is not an operational,
> flight-safety or mission-critical system.

## Table of contents

1. [Problem statement](#problem-statement)
2. [Solution](#solution)
3. [Why AstroGuard is different](#why-astroguard-is-different)
4. [Key features](#key-features)
5. [Architecture](#architecture)
6. [Design decisions and trade-offs](#design-decisions-and-trade-offs)
7. [Technology stack](#technology-stack)
8. [Prerequisites](#prerequisites)
9. [Windows installation](#windows-installation)
10. [Linux/macOS installation](#linuxmacos-installation)
11. [Environment variables](#environment-variables)
12. [Backend startup](#backend-startup)
13. [Frontend startup](#frontend-startup)
14. [Docker startup](#docker-startup)
15. [API usage](#api-usage)
16. [Dashboard functionality](#dashboard-functionality)
17. [3D visualization](#3d-visualization)
18. [Project structure](#project-structure)
19. [Testing](#testing)
20. [Test results](#actual-test-results)
21. [Benchmarks](#actual-benchmarks)
22. [Development history](#phase-1-10-development-history)
23. [Roadmap](#roadmap)
24. [Deployment](#deployment)
25. [Security](#security)
26. [Contributing](#contributing)
27. [License](#license)
28. [Author](#author)
29. [Acknowledgements](#acknowledgements)

## Problem statement

Spacecraft telemetry can be high dimensional, time ordered and difficult to
interpret during anomaly investigation. Connecting historical data, database
records, model results, satellite context and professional UI workflows requires
multiple independent components.

## Solution

AstroGuard combines a Python/FastAPI backend, SQLAlchemy/Alembic persistence,
ML inference, bounded local streaming adapters, a C++20 native processing
foundation and a Next.js mission-control interface. It separates verified
backend data from unavailable or demonstration states.

**Release status: not production ready.** No production authentication,
distributed broker, TLS termination, Prometheus exporter, or deployed backup
and restore process is provided. See the [phase audit](docs/PHASE1_10_AUDIT.md)
and [final release report](docs/FINAL_RELEASE_REPORT.md) before deployment.

## Why AstroGuard is different

- Explicit operational boundaries instead of unsupported live-telemetry claims.
- Defensive API normalization and unavailable-state handling.
- Reproducible backend, frontend and migration test coverage.
- Mission-control routes for telemetry, anomalies, models, orbit and weather.
- Research and portfolio focus with conservative safety language.

## Key features

- Historical SMAP/MSL telemetry ingestion and multi-channel processing.
- Temporal feature generation and supervised/unsupervised ML inference.
- Model registry, experiment and inference event persistence.
- Ground stations, satellite tracking, pass prediction and playback contracts.
- NOAA/GEOMAG-style space-weather and correlation integrations where providers
  are reachable.
- Mission-control navigation, command palette and responsive dashboards.
- Health, readiness and database status surfaces.

## Architecture

```text
Next.js dashboard
  -> Public API client
  -> FastAPI application
       -> SQLAlchemy database
       -> ML inference modules
       -> Streaming runtime
       -> Space-intelligence providers
  -> Native C++20 processing library
```

## Design decisions and trade-offs

- SQLite is the local/research default; PostgreSQL is supported through SQLAlchemy
  configuration rather than implicitly guaranteed.
- Streaming defaults to disabled; the memory adapter is process-local, and the
  SQLite adapter is durable for a single active process only. Neither is a
  distributed broker.
- External provider failures degrade to unavailable states instead of inventing
  live measurements.
- Next.js 15.5.29 is used for the patched dependency line.
- Three.js is lazy loaded and uses a low-power renderer; it is a conceptual
  visualization unless backed by verified provider data.

## Technology stack

| Area | Technology |
|---|---|
| Backend | Python 3.12, FastAPI, Uvicorn |
| Validation | Pydantic |
| Database | SQLAlchemy, Alembic, SQLite/PostgreSQL |
| ML | NumPy, scikit-learn, SciPy, joblib |
| Native | C++20, CMake |
| Frontend | Next.js 15.5.29, React 19, TypeScript |
| Visualization | Three.js, CSS |
| Testing | pytest, Node test runner, CTest |
| CI | GitHub Actions |

## Prerequisites

- Windows, Linux or macOS
- Python 3.12
- Node.js 20+
- npm
- CMake 3.20+ and a C++20 compiler for the native component
- Git

## Windows installation

From PowerShell:

```powershell
git clone https://github.com/gavneet0030/AstroGuard.git
cd AstroGuard
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[dev,database,ml]"
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-phase8.txt
Copy-Item .env.example .env
$env:DATABASE_URL = "sqlite:///artifacts/database/astroguard.db"
.\.venv\Scripts\python.exe -m alembic upgrade head
```

Frontend:

```powershell
cd frontend
Copy-Item .env.example .env.local
npm install
cd ..
```

These setup commands were based on the repository configuration and the main
backend/frontend commands were executed during release validation.

## Linux/macOS installation

```bash
git clone https://github.com/gavneet0030/AstroGuard.git
cd AstroGuard
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev,database,ml]"
python -m pip install -r backend/requirements-phase8.txt
cp .env.example .env
export DATABASE_URL=sqlite:///artifacts/database/astroguard.db
python -m alembic upgrade head
cd frontend
cp .env.example .env.local
npm install
```

The Linux/macOS command was not executed in this Windows environment.

## Environment variables

Backend variables in `.env.example`:

| Variable | Purpose |
|---|---|
| `APP_NAME` | Application name |
| `APP_ENV` | Development/test/production label |
| `API_V1_PREFIX` | API prefix |
| `CORS_ORIGINS` | Legacy CORS origin list |

See [Environment Variable Reference](docs/ENVIRONMENT_VARIABLES.md) for
database, provider, streaming and frontend configuration.

Frontend:

| Variable | Purpose |
|---|---|
| `NEXT_PUBLIC_ASTROGUARD_API_BASE_URL` | Preferred public FastAPI origin |
| `NEXT_PUBLIC_API_BASE_URL` | Compatibility fallback |

Never place credentials in `NEXT_PUBLIC_*` variables.

## Backend startup

```powershell
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m uvicorn astroguard_api.main:app --app-dir backend --reload
```

Test endpoints:

```text
http://127.0.0.1:8000/health
http://127.0.0.1:8000/ready
http://127.0.0.1:8000/docs
```

## Frontend startup

```powershell
cd frontend
npm run dev
```

Open `http://127.0.0.1:3000`.

## Docker startup

Compose includes PostgreSQL 16 plus the backend and frontend for local
development. It is not a production deployment: it does not provide TLS,
authentication, a distributed broker, metrics export, alerting, or managed
secrets. Review [Deployment Guide](docs/DEPLOYMENT_GUIDE.md) before use.

## API usage

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod http://127.0.0.1:8000/ready
Invoke-RestMethod http://127.0.0.1:8000/api/v1/ml/status
Invoke-RestMethod "http://127.0.0.1:8000/api/v1/telemetry/records?limit=5"
```

The OpenAPI UI is available at `/docs` while the FastAPI process is running.

## Dashboard functionality

- Main mission dashboard
- Mission control
- Telemetry workspace
- Anomaly intelligence
- Model registry
- Investigations
- Settings
- Space overview
- Orbit dashboard
- Space-weather dashboard
- Ground-station, tracking and pass concepts

Some detail screens remain demonstration or pending integrations and are labeled
accordingly. The dashboard does not claim provider data is live unless it has a
verified response.

## 3D visualization

The Earth visualization is lazy loaded, uses low-power Three.js rendering,
supports reduced motion and includes cleanup logic. It is a polished conceptual
render, not an assertion of live orbital telemetry. Unsupported or degraded
devices can retain the standard CSS/interface fallback.

## Project structure

```text
backend/          FastAPI application and tests
frontend/         Next.js dashboard
native/           C++20 processing component
docs/             Architecture, phase and security documentation
artifacts/        Generated evidence and historical outputs
data/             Local datasets and registry content
scripts/          Repository utilities
infrastructure/   Infrastructure artifacts
```

## Testing

```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests -q
.\.venv\Scripts\python.exe -m compileall -q backend
.\.venv\Scripts\python.exe -m alembic heads
cd frontend
npm run typecheck
npm test
npm run lint
npm run build
```

Browser acceptance (with backend and frontend running):

```powershell
cd frontend
npm run test:browser
```

## Actual test results

Verified on 2026-12-08:

- Backend: 503 tests passed, including a fresh SQLite database migrated with
  Alembic before the suite.
- Frontend: 198 tests passed.
- Frontend TypeScript and ESLint: passed.
- Production build: passed; 14 routes generated.
- Playwright: 20 desktop/mobile route checks passed against the built app.
- Production npm audit: zero vulnerabilities.
- Python pip-audit: no third-party vulnerabilities reported; the local
  `astroguard` project itself is not a PyPI package and is excluded.
- Latest known GitHub CI before this update failed because its fresh test
  database had not been migrated; the workflow now migrates before testing.
- The native CI job passed CMake configure/build and CTest on the base commit.
- Local Docker daemon and a supported local C++20 compiler were unavailable.
- PostgreSQL backup/restore, production TLS, authentication and monitoring were
  not verified or implemented.

## Actual benchmarks

No independently reproducible production benchmark was available. No latency,
throughput or ML accuracy numbers are presented as measured benchmarks.

## Phase 1-10 development history

- **Phase 1:** Foundation and native/runtime configuration.
- **Phase 2:** Telemetry ingestion, channel acquisition and preprocessing.
- **Phase 3:** ML inference and model artifact foundations.
- **Phase 4:** SQLAlchemy and Alembic database implementation.
- **Phase 5:** Streaming contracts, runtime, memory adapter and single-process
  SQLite durable adapter; distributed delivery remains outstanding.
- **Phase 6:** Mission-control foundation.
- **Phase 7:** Mission-control UI and workspaces.
- **Phase 8:** Ground-station, tracking, weather and anomaly intelligence.
- **Phase 9:** Integration scope was discovered and documented, but the original
  historical contract was not available.
- **Phase 10:** Stabilization scope was implemented where documented.

See [docs/PHASE1_10_AUDIT.md](docs/PHASE1_10_AUDIT.md).

## Roadmap

- Production authentication and authorization.
- Distributed streaming with durable acknowledgements and recovery.
- Isolated PostgreSQL backup/restore evidence and operational automation.
- TLS termination, metrics export and actionable alerting.
- Real provider credentials and scheduled freshness checks.
- Expanded browser journeys, accessibility, tablet and visual acceptance.
- Container and hosted-deployment manifests.
- Independently evaluated ML benchmarks.

## Deployment

GitHub Actions can validate backend and frontend work. Hosting requires explicit
configuration for Python, Node.js or containers, TLS, database credentials,
CORS origins and external provider secrets. No cloud target or demo URL is
invented by this repository.

## Security

See [docs/SECURITY_REVIEW.md](docs/SECURITY_REVIEW.md). Never commit `.env`,
private keys, local databases or provider credentials.

Operational status and required controls are documented in the
[authentication guide](docs/AUTHENTICATION_GUIDE.md),
[streaming architecture](docs/STREAMING_ARCHITECTURE.md),
[TLS deployment guide](docs/TLS_DEPLOYMENT_GUIDE.md),
[monitoring guide](docs/MONITORING_AND_ALERTING.md), and
[backup/recovery guide](docs/BACKUP_AND_RECOVERY.md).

## Contributing

Contributions should preserve honest data-state labels and research disclaimers.
Run the backend and frontend test gates before requesting review. Do not commit
generated artifacts or local databases.

## License

MIT License. See [LICENSE](LICENSE).

## Author

Gavneet Singh

## Acknowledgements

- NASA-hosted public datasets and data concepts used for research context.
- NOAA and public space-weather providers referenced by the implementation.
- Open-source FastAPI, SQLAlchemy, Next.js, React, Three.js and Python ecosystem
  projects.
