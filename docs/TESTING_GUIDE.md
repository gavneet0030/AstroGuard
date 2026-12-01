# Testing Guide

## Backend

```powershell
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

The browser test verifies desktop and mobile HTTP responses, route loading and
serious browser console/page diagnostics for the main dashboard and space routes.

## Native

Use GCC 10+, Clang 12+ or a supported MSVC toolchain:

```powershell
cmake -S native -B build/native -DCMAKE_BUILD_TYPE=Release
cmake --build build/native --parallel 2
ctest --test-dir build/native --output-on-failure
```
