# AstroGuard Phase 8.7–8.10

## Scope
- 8.7 Mission planning: UTC-normalized schedule windows, deterministic candidate-window selection, satellite/resource conflict detection, and per-mission audit history.
- 8.8 Geospatial playback: bounded sampled SGP4 ground-track frames, timestamps, coordinates, antimeridian-aware source segments, and explicit model limitations.
- 8.9 Reports: bounded JSON and CSV exports; optional PDF export using ReportLab.
- 8.10 Acceptance: API manifest and regression tests for planning, conflict handling, audit, and exports.

## API
- `POST /api/v1/space/missions/{id}/schedule`
- `POST /api/v1/space/missions/{id}/plan`
- `GET /api/v1/space/missions/{id}/timeline`
- `GET /api/v1/space/missions/{id}/audit`
- `GET /api/v1/space/tracking/{norad_id}/playback`
- `GET /api/v1/space/reports/missions.json`
- `GET /api/v1/space/reports/missions.csv`
- `GET /api/v1/space/reports/missions.pdf`
- `GET /api/v1/space/acceptance`

## Storage and migration
Uses the existing Phase 8 SQLite mission store and adds `phase8_mission_audit` with `CREATE TABLE IF NOT EXISTS`. It does not modify the Alembic-managed application database or its current head revision.

## Constraints and limitations
- Planning is advisory; it does not issue spacecraft commands or reserve external ground-station resources.
- Satellite exclusivity is a local schedule conflict rule, not a collision-avoidance assessment.
- Playback is sampled SGP4 ground-track data. It is not continuous telemetry or precision navigation.
- Existing tracking conversion uses GMST approximation and WGS84 geodetic output; no high-precision IAU Earth-orientation corrections are introduced.
- PDF is optional. Without ReportLab, the PDF endpoint returns HTTP 503 with installation guidance; CSV and JSON remain available.
- Exports are capped at 5,000 missions.
- The mission store remains a dedicated SQLite store, separate from the core Alembic database.
