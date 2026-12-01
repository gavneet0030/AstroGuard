# Phase 8 Part 6 — Advanced Anomaly Intelligence

Adds a satellite anomaly assessment API using the existing Phase 3
`InferenceService`, the Part 8.5 NOAA temporal-correlation engine, and the
Alembic-managed database.

## Endpoints

- `GET /api/v1/space/anomalies/health`
- `POST /api/v1/space/anomalies/evaluate`
- `GET /api/v1/space/anomalies?channel=a-1&norad_id=25544&limit=100`
- `GET /api/v1/space/anomalies/{event_id}`

One request represents one feature vector and one satellite event. The API
wraps the vector in a single-row matrix for the current ML service.

## Persistence

Each result is stored in `satellite_anomaly_events`. Its corresponding
`satellite.anomaly.evaluated` audit event is written in the same transaction.
The new Alembic revision is `8a6f2c91d4e7`, following `631d80c15b6b`.

## Score and safety semantics

`anomaly_score` is the raw model-specific score. It is not normalized to a
probability and should not be compared across model families without
calibration. The binary prediction uses the model artifact's existing
threshold.

NOAA correlation is optional. If unavailable, the ML result is still retained.
The Part 8.5 association score is heuristic temporal association, not a
validated probability or proof of causation.

This remains a research prototype, not an operational spacecraft
flight-safety, collision-avoidance, or command system.