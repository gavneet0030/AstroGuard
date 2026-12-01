# AstroGuard Phase 8 Part 5 — Space-Weather Correlation Engine

## Purpose

Compare a satellite anomaly timestamp with nearby NOAA space-weather
observations. The output is an explainable heuristic association indicator.

## API

Routes are mounted beneath the existing Phase 8 space-intelligence router:

- `GET /correlation/health`
- `POST /correlation/evaluate`

## Example request

```json
{
  "norad_id": 25544,
  "event_type": "telemetry_anomaly",
  "observed_at": "2026-11-16T12:00:00Z",
  "severity": 3,
  "description": "Unexpected telemetry deviation"
}
```

## Inputs used

- NOAA planetary Kp index
- NOAA solar-wind plasma speed
- NOAA interplanetary magnetic-field Bz GSM component

The engine selects the nearest record within three hours of the event time.

## Heuristic score

Kp:
- Kp >= 4: 12 points
- Kp >= 5: 25 points
- Kp >= 7: 35 points

Solar-wind speed:
- >= 500 km/s: 10 points
- >= 700 km/s: 20 points

Bz GSM:
- < 0 nT: 8 points
- <= -5 nT: 20 points
- <= -10 nT: 30 points

The combined score is capped at 100.

## Confidence and coverage

The response reports:
- number of matched products
- data coverage
- temporal proximity-adjusted confidence
- provider errors
- observation timestamps and threshold evidence

Confidence is not a calibrated statistical probability.

## Interpretation limits

The score is not:
- a probability of satellite failure
- a collision probability
- an orbital decay calculation
- a radiation-dose estimate
- a causal attribution
- an operational safety decision

Temporal coincidence is not causation. This engine is a triage aid for analysts,
not a validated spacecraft-risk model.

## Persistence

This installment does not persist correlation evaluations. NOAA cache remains
process-local as implemented in Part 3.

## Testing

Tests use mocked NOAA provider responses. No live network request is required.