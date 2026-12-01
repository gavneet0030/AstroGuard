"use client";

import React, { useCallback, useEffect, useState } from "react";

type Satellite = {
  name: string;
  norad_id: number;
  line1: string;
  line2: string;
  source: string;
};

type Mission = {
  id: number;
  name: string;
  objective: string;
  status: string;
  satellite_norad_id?: number | null;
  created_at: string;
};
type WeatherRecord = Record<string, unknown>;

type WeatherResponse = {
  source?: string;
  fetched_at?: number;
  record_count?: number;
  records?: WeatherRecord[];
};

type OrbitalPosition = {
  timestamp: string;
  frame: string;
  latitude: number;
  longitude: number;
  altitude_km: number;
  source: string;
  position_teme_km: { x: number; y: number; z: number };
  velocity_teme_km_s: { x: number; y: number; z: number };
};

type PositionResponse = {
  satellite: Satellite;
  position: OrbitalPosition;
};

type PassRecord = {
  start: string;
  end: string;
  maximum_elevation_deg: number;
  maximum_elevation_at: string;
  prediction_resolution_seconds: number;
  method: string;
};


const API = (
  process.env.NEXT_PUBLIC_ASTROGUARD_API_BASE_URL ??
  process.env.NEXT_PUBLIC_API_BASE_URL ??
  "http://127.0.0.1:8000"
)
  .replace(/\/$/, "");

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API}/api/v1/space${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(options?.headers || {}),
    },
    cache: "no-store",
  });
  if (!response.ok) {
    const message = await response.text();
    throw new Error(`API ${response.status}: ${message.slice(0, 300)}`);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export default function SpaceIntelligencePage() {
  const [satellites, setSatellites] = useState<Satellite[]>([]);
  const [missions, setMissions] = useState<Mission[]>([]);
  const [weather, setWeather] = useState<WeatherResponse | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [position, setPosition] = useState<PositionResponse | null>(null);
  const [passes, setPasses] = useState<PassRecord[]>([]);
  const [latitude, setLatitude] = useState("28.6139");
  const [longitude, setLongitude] = useState("77.2090");
  const [missionName, setMissionName] = useState("");
  const [missionObjective, setMissionObjective] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setBusy(true);
    setError("");
    try {
      const [satelliteResult, missionResult, weatherResult] = await Promise.allSettled([
        request<{items: Satellite[]}>("/satellites?limit=100"),
        request<{items: Mission[]}>("/missions"),
        request<WeatherResponse>("/weather"),
      ]);
      if (satelliteResult.status === "fulfilled") {
        setSatellites(satelliteResult.value.items || []);
      } else {
        setError(String(satelliteResult.reason));
      }
      if (missionResult.status === "fulfilled") {
        setMissions(missionResult.value.items || []);
      }
      if (weatherResult.status === "fulfilled") {
        setWeather(weatherResult.value);
      }
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  async function showPosition(id: number) {
    setSelected(id);
    setError("");
    try {
      setPosition(await request<PositionResponse>(`/satellites/${id}/position`));
    } catch (e) {
      setError(String(e));
      setPosition(null);
    }
  }

  async function calculatePasses() {
    if (!selected) return;
    setError("");
    try {
      const result = await request<{ passes: PassRecord[] }>(`/passes/${selected}`, {
        method: "POST",
        body: JSON.stringify({
          latitude: Number(latitude),
          longitude: Number(longitude),
          altitude_m: 0,
          hours: 24,
          minimum_elevation_deg: 10,
          step_seconds: 30,
        }),
      });
      setPasses(result.passes || []);
    } catch (e) {
      setError(String(e));
    }
  }

  async function createMission(event: React.FormEvent) {
    event.preventDefault();
    if (!missionName.trim() || !missionObjective.trim()) return;
    setError("");
    try {
      await request("/missions", {
        method: "POST",
        body: JSON.stringify({
          name: missionName,
          objective: missionObjective,
          satellite_norad_id: selected,
          status: "planned",
          metadata: { created_from: "space-workspace" },
        }),
      });
      setMissionName("");
      setMissionObjective("");
      await load();
    } catch (e) {
      setError(String(e));
    }
  }

  return (
    <main className="min-h-screen space-y-6 bg-slate-950 p-5 text-slate-100 md:p-8">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <p className="text-xs uppercase tracking-[0.25em] text-cyan-400">
            AstroGuard / Phase 08
          </p>
          <h1 className="mt-2 text-3xl font-semibold">Space Intelligence</h1>
          <p className="mt-2 text-sm text-slate-400">
            Satellite catalog, orbital position, pass predictions and mission planning.
          </p>
        </div>
        <button onClick={() => void load()}
          className="rounded-lg border border-cyan-700 px-4 py-2 text-sm hover:bg-cyan-950"
          disabled={busy}>
          {busy ? "Refreshing..." : "Refresh data"}
        </button>
      </header>

      {error && <div role="alert" className="rounded-lg border border-red-800 bg-red-950/40 p-3 text-sm text-red-200">{error}</div>}

      <section className="grid gap-4 md:grid-cols-3">
        <article className="rounded-xl border border-slate-800 bg-slate-900 p-4">
          <p className="text-xs text-slate-400">Catalog records loaded</p>
          <p className="mt-2 text-3xl font-semibold">{satellites.length}</p>
          <p className="mt-1 text-xs text-slate-500">CelesTrak external catalog</p>
        </article>
        <article className="rounded-xl border border-slate-800 bg-slate-900 p-4">
          <p className="text-xs text-slate-400">Mission plans</p>
          <p className="mt-2 text-3xl font-semibold">{missions.length}</p>
          <p className="mt-1 text-xs text-slate-500">Persisted in Phase 8 mission store</p>
        </article>
        <article className="rounded-xl border border-slate-800 bg-slate-900 p-4">
          <p className="text-xs text-slate-400">Space weather records</p>
          <p className="mt-2 text-3xl font-semibold">{weather?.record_count ?? "â€”"}</p>
          <p className="mt-1 text-xs text-slate-500">{weather?.source ?? "Provider not available"}</p>
        </article>
      </section>

      <section className="grid gap-5 xl:grid-cols-2">
        <article className="rounded-xl border border-slate-800 bg-slate-900 p-4">
          <h2 className="text-lg font-semibold">Satellite catalog</h2>
          <p className="mb-4 mt-1 text-xs text-slate-400">Select a satellite to calculate its current position.</p>
          <div className="max-h-[420px] space-y-2 overflow-auto">
            {satellites.map((satellite) => (
              <button key={satellite.norad_id}
                onClick={() => void showPosition(satellite.norad_id)}
                className={`w-full rounded-lg border p-3 text-left ${
                  selected === satellite.norad_id
                    ? "border-cyan-500 bg-cyan-950/40"
                    : "border-slate-800 bg-slate-950 hover:border-slate-600"
                }`}>
                <span className="block text-sm font-medium">{satellite.name}</span>
                <span className="text-xs text-slate-500">NORAD ID: {satellite.norad_id}</span>
              </button>
            ))}
            {!satellites.length && <p className="text-sm text-slate-500">No catalog records available.</p>}
          </div>
        </article>

        <article className="rounded-xl border border-slate-800 bg-slate-900 p-4">
          <h2 className="text-lg font-semibold">Orbital position</h2>
          {!position && <p className="mt-4 text-sm text-slate-500">Select a satellite to view its propagated position.</p>}
          {position?.position && (
            <div className="mt-4 space-y-3 text-sm">
              <p className="text-cyan-300">{position.satellite.name}</p>
              <p>Latitude: <strong>{position.position.latitude.toFixed(4)}Â°</strong></p>
              <p>Longitude: <strong>{position.position.longitude.toFixed(4)}Â°</strong></p>
              <p>Altitude: <strong>{position.position.altitude_km.toFixed(2)} km</strong></p>
              <p>Calculation: {position.position.source}</p>
              <p className="break-all text-xs text-slate-500">{position.position.timestamp}</p>
            </div>
          )}
          <div className="mt-6 grid grid-cols-2 gap-3">
            <label className="text-xs text-slate-400">Observer latitude
              <input value={latitude} onChange={e => setLatitude(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 p-2 text-sm text-white"/>
            </label>
            <label className="text-xs text-slate-400">Observer longitude
              <input value={longitude} onChange={e => setLongitude(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 p-2 text-sm text-white"/>
            </label>
          </div>
          <button onClick={() => void calculatePasses()} disabled={!selected}
            className="mt-3 rounded-lg bg-cyan-700 px-4 py-2 text-sm font-medium disabled:opacity-40">
            Calculate 24-hour passes
          </button>
          <div className="mt-4 space-y-2">
            {passes.map((pass, index) => (
              <div key={index} className="rounded-lg border border-slate-800 p-3 text-xs">
                <p>Rise: {pass.start}</p>
                <p>Set: {pass.end}</p>
                <p>Maximum elevation: {pass.maximum_elevation_deg}Â°</p>
              </div>
            ))}
          </div>
        </article>
      </section>

      <section className="grid gap-5 xl:grid-cols-2">
        <article className="rounded-xl border border-slate-800 bg-slate-900 p-4">
          <h2 className="text-lg font-semibold">Mission planner</h2>
          <form onSubmit={createMission} className="mt-4 space-y-3">
            <input value={missionName} onChange={e => setMissionName(e.target.value)}
              placeholder="Mission name" required minLength={2}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 p-3 text-sm"/>
            <textarea value={missionObjective} onChange={e => setMissionObjective(e.target.value)}
              placeholder="Mission objective" required minLength={3} rows={3}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 p-3 text-sm"/>
            <p className="text-xs text-slate-500">
              Selected satellite: {selected ?? "None"}
            </p>
            <button type="submit" className="rounded-lg bg-cyan-700 px-4 py-2 text-sm">
              Create mission plan
            </button>
          </form>
        </article>

        <article className="rounded-xl border border-slate-800 bg-slate-900 p-4">
          <h2 className="text-lg font-semibold">Persisted missions</h2>
          <div className="mt-4 space-y-2">
            {missions.map(mission => (
              <div key={mission.id} className="rounded-lg border border-slate-800 p-3">
                <div className="flex justify-between gap-2">
                  <p className="text-sm font-medium">{mission.name}</p>
                  <span className="text-xs text-cyan-300">{mission.status}</span>
                </div>
                <p className="mt-1 text-xs text-slate-400">{mission.objective}</p>
                <p className="mt-2 text-xs text-slate-600">Mission #{mission.id}</p>
              </div>
            ))}
            {!missions.length && <p className="text-sm text-slate-500">No missions created yet.</p>}
          </div>
        </article>
      </section>

      <footer className="text-xs text-slate-500">
        Orbital positions are SGP4-derived estimates using current TLE data. Pass predictions
        use sampled time steps and are not operational spacecraft commands. External data
        freshness depends on provider availability.
      </footer>
    </main>
  );
}
