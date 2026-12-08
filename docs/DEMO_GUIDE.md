# AstroGuard Demo Guide

This guide starts the local application with an isolated SQLite database,
checks the real backend/provider paths, and captures fallback screenshots.
It does not bypass authentication or relabel sample dashboard content as live.

## Before the demonstration

Use the repository's Windows installation instructions in the README if Python
or Node dependencies are not installed. From the repository root, prepare a
dedicated demo database and apply its migrations:

```powershell
New-Item -ItemType Directory -Force artifacts\database | Out-Null
$env:DATABASE_URL = "sqlite:///artifacts/database/astroguard_demo.sqlite3"
$env:ASTROGUARD_SPACE_DATABASE = "artifacts/database/astroguard_demo.sqlite3"
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m alembic upgrade head
```

Keep the API and frontend in separate PowerShell terminals. In the API
terminal, from the repository root:

```powershell
$env:DATABASE_URL = "sqlite:///artifacts/database/astroguard_demo.sqlite3"
$env:ASTROGUARD_SPACE_DATABASE = "artifacts/database/astroguard_demo.sqlite3"
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m uvicorn astroguard_api.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

In the frontend terminal:

```powershell
Set-Location frontend
$env:NEXT_PUBLIC_ASTROGUARD_SPACE_API_BASE_URL = "http://127.0.0.1:8000/api/v1/space"
npm run build
npm run start -- --hostname 127.0.0.1 --port 3000
```

The production build is recommended for a smoother presentation. If rebuilding
is impractical, use `npm run dev -- --hostname 127.0.0.1 --port 3000` instead;
initial page compilation may take longer. If either service is restarted, retain
the same database and API URL settings.

## Readiness checks and walkthrough

Confirm the API and frontend before presenting:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/ready
Invoke-WebRequest http://127.0.0.1:3000/ -UseBasicParsing
Invoke-WebRequest http://127.0.0.1:3000/space/orbit -UseBasicParsing
Invoke-WebRequest http://127.0.0.1:3000/space/weather -UseBasicParsing
```

Recommended order:

1. Open [Mission Control](http://127.0.0.1:3000/). Its interface, charts,
   sample metrics, and workflow examples are explicitly marked as demo content;
   do not present them as live spacecraft telemetry.
2. Open [Orbital Mission Control](http://127.0.0.1:3000/space/orbit). Wait for
   **Catalogue connected**, enter NORAD ID `25544` (ISS), then select **Load
   ground track**. Confirm **Track loaded** and the ISS state/track details.
   The route reads CelesTrak TLE data and propagates the orbit in the backend.
3. Open [Space Weather](http://127.0.0.1:3000/space/weather). Read the Kp
   observation together with its provider timestamp. The timestamp is the
   observation time, not the dashboard refresh time.
4. Visit [Space Intelligence](http://127.0.0.1:3000/space) for the other space
   tools. Other dashboard routes are also available from the application
   navigation; use the login flow normally where access is required.

### Provider limitations

The last live validation confirmed CelesTrak catalog data and successful ISS
state/ground-track propagation. The configured CelesTrak `active` group
returned HTTP 403 while the official `stations` group was reachable; the
backend uses that real-data fallback and marks its source as
`CelesTrak stations fallback`. It is a smaller catalogue, not the full active
catalogue.

NOAA returned a numeric Kp observation, but the solar-wind plasma and magnetic
feed URLs returned HTTP 404. The weather page correctly labels the summary as
partial and lists unavailable feeds; solar-wind measurements are therefore
absent, not simulated. The returned NOAA alert messages may be older than the
dashboard refresh time; they are ordered by issue time, and their timestamps
must be checked before describing them as current. Provider availability and
observation timestamps can change. Refresh the page during the demo and explain
any partial status rather than hiding it.

The home dashboard's figures and workflows are labeled demo/interface content.
They are not provider observations. Do not remove those labels or imply that
the page is connected to operational mission systems.

## Fallback screenshots

After both services are running and provider data has been checked, capture
desktop screenshots:

```powershell
Set-Location frontend
$env:ASTROGUARD_FRONTEND_URL = "http://127.0.0.1:3000"
$env:ASTROGUARD_SPACE_API_BASE_URL = "http://127.0.0.1:8000/api/v1/space"
npm run demo:screenshots
```

The script validates a non-empty CelesTrak catalog, ISS state and ground track,
and a numeric NOAA Kp observation before saving:

- [Mission Control fallback](demo-screenshots/mission-control.png)
- [ISS orbit fallback](demo-screenshots/orbit-iss.png)
- [NOAA weather fallback](demo-screenshots/space-weather-noaa.png)
- [Capture manifest](demo-screenshots/capture-manifest.json)

The manifest records the capture time, provider status, Kp observation time,
and unavailable feeds. Each image also carries an in-image archived-fallback
timestamp. These files are **archived fallback captures**, not a live dashboard
or proof of current provider availability. If live access fails, say so and
explicitly identify the screenshots as archived.

## Troubleshooting

- **API readiness fails:** Check the API terminal and confirm the demo database
  migration completed. Do not switch to or overwrite a production database.
- **Orbit catalogue unavailable:** Check backend connectivity and retry once
  with **Refresh catalogue**. Do not use the home page's sample metrics as a
  substitute for the live orbit view.
- **NOAA status is partial or unavailable:** Show the page's provider warning
  and timestamps. Do not substitute cached screenshots as current data.
- **Frontend still shows an old API URL:** Rebuild after setting
  `NEXT_PUBLIC_ASTROGUARD_SPACE_API_BASE_URL`.
- **Authentication is requested:** Use the configured login flow and an
  authorized account. Do not disable auth or use undocumented bypasses.
