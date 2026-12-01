# AstroGuard Phase 8 - Part 2
## Earth Visualization and Orbit Workspace

### Route

`/space/orbit`

This route is additive. The existing `/space` dashboard is not replaced.

### Frontend components

- `app/space/orbit/page.tsx`
- `components/astroguard/space-orbit-workspace.tsx`
- `components/astroguard/space-orbit-workspace.module.css`
- `lib/space/orbit-contracts.ts`

### API base URL

Default:

`http://127.0.0.1:8000/api/v1/space`

Optional environment override:

`NEXT_PUBLIC_ASTROGUARD_SPACE_API_BASE_URL`

Example `.env.local`:

`NEXT_PUBLIC_ASTROGUARD_SPACE_API_BASE_URL=http://127.0.0.1:8000/api/v1/space`

The workspace also provides a runtime API base URL field.

Do not put private API keys or secrets in a `NEXT_PUBLIC_` environment variable. Public Next.js variables are exposed to browser code.

### API calls

- `GET /tracking/catalog?limit=100`
- `GET /tracking/{norad_id}/ground-track`
- `GET /tracking/{norad_id}/state`

### Visualisation

The map uses an equirectangular SVG projection.

- Longitude is mapped to the horizontal axis.
- Latitude is mapped to the vertical axis.
- Ground-track segments are rendered independently.
- Antimeridian segmentation prevents a long cross-map line.
- The current playback point is highlighted.
- Playback advances over the discrete ground-track samples.

The illustrative land shapes are simplified visual guides, not authoritative geographic boundary data.

### Playback

- Play
- Pause
- Reset
- Manual timeline seek
- 0.5x, 1x, 2x, 4x and 8x playback speed

Playback is a visual replay of returned samples. It does not run a new orbital propagation at every animation frame.

### Coordinate model

The displayed ground track inherits the Part 1 approximation:

- SGP4 propagation.
- TEME to approximate ECEF using GMST.
- WGS84 geodetic latitude and longitude.

This is not precision navigation output.

### Validation

From the frontend directory:

`npm run lint`

`npx tsc --noEmit`

`npm run build`

### Manual acceptance

1. Start the FastAPI backend.
2. Confirm the tracking health and catalogue endpoints respond.
3. Start the Next.js frontend.
4. Open `/space/orbit`.
5. Confirm catalogue records load.
6. Select a satellite.
7. Load the ground track.
8. Confirm map path and telemetry cards appear.
9. Start playback.
10. Pause, reset and seek the timeline.
11. Change the prediction window and sampling interval.
12. Confirm API errors are visible and dismissible.

### Known limitations

- This is a 2D equirectangular map, not a 3D globe.
- Land silhouettes are illustrative.
- No external tile provider or mapping API is required.
- Browser playback is sample-based.
- Satellite state and ground-track endpoints are separate requests and may represent slightly different timestamps.
- CORS and backend API routing must be configured by the existing application.