# Contributing

## Setup

Use Python 3.12 for the backend and Node.js 20 for the frontend.

## Validation

Run before submitting changes:

```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests -q
.\.venv\Scripts\python.exe -m compileall -q backend
cd frontend
npm run typecheck
npm test
npm run lint
npm run build
```

## Change boundaries

- Do not add fake live telemetry or NASA affiliation claims.
- Preserve unavailable, cached, simulated and live data distinctions.
- Do not commit `.env`, credentials, local databases or generated artifacts.
- Review migrations rather than rewriting historical revisions.
- Add a focused regression test for behavioral fixes.
