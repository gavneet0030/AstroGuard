# Testing Guide

## Backend

```powershell
New-Item -ItemType Directory -Force artifacts\database | Out-Null
$env:DATABASE_URL = "sqlite:///artifacts/database/test-suite.sqlite3"
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m pytest backend\tests -q
.\.venv\Scripts\python.exe -m compileall -q backend
.\.venv\Scripts\python.exe -m alembic heads
.\.venv\Scripts\python.exe -m pip_audit
```

## Frontend

```powershell
cd frontend
npm run typecheck
npm test
npm run lint
npm run build
npm audit --omit=dev --audit-level=high
```

## Browser acceptance

Start the backend on port 8000 and frontend on port 3000, then run:

```powershell
cd frontend
npm run test:browser
```

The browser script checks ten routes at desktop and mobile viewport sizes (20
route/viewport checks), HTTP status, and console warnings/errors and page errors.
It does not cover complete user journeys, tablet layouts, accessibility audits,
visual regression, loading/error states, or authenticated workflows.

## Native

Use GCC 10+, Clang 12+ or a supported MSVC toolchain:

```powershell
cmake -S native -B build/native -DCMAKE_BUILD_TYPE=Release
cmake --build build/native --parallel 2
ctest --test-dir build/native --output-on-failure
```

The GitHub Actions `native` job runs these steps on Ubuntu. Local GCC 6.3 is
below the required version and CMake must reject it.

## Integration limitations

The test suite does not prove production identity/session security, a
distributed broker, PostgreSQL backup/restore, TLS provisioning, monitoring
alerts, or live provider freshness. Run those checks only in isolated test
environments and record evidence separately. Never point migration or restore
tests at production.
