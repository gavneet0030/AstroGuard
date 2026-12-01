# AstroGuard Phase 8 - Part 1
## Satellite Tracking Engine

### Scope

Part 1 adds a backend satellite tracking engine based on:

- TLE records supplied by the existing Phase 8 catalogue provider.
- SGP4 propagation using the `sgp4` Python package.
- TEME-to-ECEF rotation using a Greenwich Mean Sidereal Time approximation.
- WGS84 geodetic latitude, longitude and ellipsoidal altitude.
- Bounded ground-track sampling.
- Antimeridian segmentation for map rendering.
- In-memory tracking history with a bounded per-satellite capacity.
- FastAPI tracking endpoints.

### API prefix

The tracking router is mounted under the existing Phase 8 space router.

Expected API base:

`/api/v1/space/tracking`

### Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Tracking engine health |
| GET | `/catalog` | Tracking-compatible satellite catalogue |
| GET | `/{norad_id}/state` | Propagated satellite state |
| GET | `/{norad_id}/ground-track` | Sampled ground track |
| GET | `/{norad_id}/history` | In-memory state history |
| DELETE | `/{norad_id}/history` | Clear one satellite history |

### Ground-track parameters

- `start`: optional ISO-8601 timestamp.
- `duration_minutes`: 1 to 1440.
- `step_seconds`: 5 to 600.
- Maximum generated points: 2000.

Example:

`GET /api/v1/space/tracking/25544/ground-track?duration_minutes=90&step_seconds=60`

### Coordinate model

SGP4 produces position and velocity in the TEME frame.

The implementation rotates TEME coordinates into an approximate Earth-fixed frame using GMST. The ECEF position is then converted to WGS84 geodetic coordinates.

This is an approximation. The implementation does not apply:

- IAU Earth orientation transformations.
- UT1 corrections.
- Polar motion.
- High-precision precession/nutation models.

The output is intended for tracking visualisation and exploratory analytics, not precision navigation or safety-critical operations.

### History behaviour

Tracking history is held in process memory.

- Each satellite has a bounded deque.
- The default capacity is 500 records per satellite.
- Restarting the backend clears this history.
- This is not a persistent telemetry archive.
- Later Phase 8 work can add durable storage and event streaming.

### Testing

Run from the backend directory:

`python -m pytest tests/test_phase8_3_tracking.py -q`

Run the Phase 8 regression tests:

`python -m pytest tests/test_phase8_3_tracking.py tests/test_phase8_2_ground_station_intelligence.py tests/test_phase8_space_intelligence.py -q`

### Known limitations

1. TLE age and quality directly affect propagation accuracy.
2. The Earth rotation conversion is approximate.
3. Ground-track points are discrete samples.
4. In-memory history is process-local.
5. Live provider availability is not guaranteed by the tracking engine.