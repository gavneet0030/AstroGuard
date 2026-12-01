# AstroGuard Phase 8 - Space Intelligence

## Implemented capabilities

- CelesTrak active satellite TLE catalog ingestion.
- TLE parsing and catalog cache.
- SGP4 propagation.
- TEME to approximate Earth-fixed conversion using GMST.
- WGS84 geodetic position conversion.
- Sampled satellite pass predictions.
- NOAA SWPC planetary K-index data retrieval.
- SQLite mission plan persistence.
- Mission CRUD API.
- CSV mission report.
- Next.js Space Intelligence workspace.

## API routes

- GET /api/v1/space/health
- GET /api/v1/space/satellites
- GET /api/v1/space/satellites/{norad_id}
- GET /api/v1/space/satellites/{norad_id}/position
- POST /api/v1/space/passes/{norad_id}
- GET /api/v1/space/weather
- GET /api/v1/space/missions
- POST /api/v1/space/missions
- GET /api/v1/space/missions/{mission_id}
- PATCH /api/v1/space/missions/{mission_id}
- DELETE /api/v1/space/missions/{mission_id}
- GET /api/v1/space/reports/missions.csv

## Configuration

- ASTROGUARD_CELESTRAK_URL
- ASTROGUARD_NOAA_KP_URL
- ASTROGUARD_SPACE_HTTP_TIMEOUT
- ASTROGUARD_SPACE_CATALOG_TTL
- ASTROGUARD_SPACE_MAX_CATALOG
- ASTROGUARD_SPACE_DATABASE

## Limitations to validate

- CelesTrak and NOAA require network availability.
- TLE data has finite validity and accuracy.
- Pass prediction uses discrete sampling, not root-finding refinement.
- TEME conversion uses GMST approximation; it is not a full IAU high-precision frame transformation.
- Mission persistence is in a dedicated SQLite database, not yet unified with the core application database.
- Mission planning is a planning workspace, not spacecraft command execution.
- External provider rate limits and terms must be respected.