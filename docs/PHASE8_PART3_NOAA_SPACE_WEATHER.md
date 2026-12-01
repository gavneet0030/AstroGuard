# AstroGuard Phase 8 Part 3 — NOAA Space-Weather Intelligence

## Scope

This installment adds a bounded NOAA SWPC data integration.

Products:
- Planetary Kp index
- Solar-wind plasma observations
- Solar-wind magnetic-field observations
- NOAA space-weather alerts

## API

These routes are mounted below the existing Phase 8 space router:

- `GET /weather/health`
- `GET /weather/kp?limit=48`
- `GET /weather/solar-wind?limit=100`
- `GET /weather/alerts?limit=50`
- `GET /weather/summary`

The complete application prefix depends on the existing FastAPI mounting configuration.

## Reliability controls

- HTTP timeout: 12 seconds
- Response size limit: 5 MiB
- Cache TTL: 180 seconds
- Cache capacity: 32 product entries
- Feed record limit: 1–500
- Provider errors are returned as HTTP 502 for individual feed endpoints.
- Summary endpoint returns partial results if one or more feeds fail.

## Data handling

NOAA table products are converted from header-row JSON into records.
Malformed rows are skipped. Numeric summary values are parsed only when
finite. Raw feed fields are retained in the records for traceability.

## Important limitations

- This is an observation-ingestion layer, not a geomagnetic forecast.
- Kp is a planetary geomagnetic index, not a local magnetic measurement.
- Solar-wind values are upstream observations and may have measurement latency.
- This installment does not calculate satellite drag, collision probability,
  radiation dose, or spacecraft risk.
- It does not yet correlate space weather with satellite anomalies.
- Cache is process-local and is not a durable historical archive.
- Tests mock NOAA responses and do not require live network access.

## Validation

Run the Part 3 test file and the existing Phase 8 regression tests.