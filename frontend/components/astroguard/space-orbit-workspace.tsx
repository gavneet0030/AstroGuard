"use client";

// ASTROGUARD_PHASE8_PART2
// Standalone satellite orbit visualisation workspace.

import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import styles from "./space-orbit-workspace.module.css";

import {
  formatAltitude,
  formatCoordinate,
  formatTimestamp,

  getTrackPointAt,
  getTrackProgress,
  isValidGroundTrackPoint,
  safeBaseUrl,
  splitTrackAtDateline,
  type GroundTrackPoint,
  type GroundTrackResponse,
  type SatelliteCatalogItem,
  type SatelliteCatalogResponse,
  type TrackingState,
} from "../../lib/space/orbit-contracts";

const DEFAULT_API_BASE =
  process.env.NEXT_PUBLIC_ASTROGUARD_SPACE_API_BASE_URL ??
  "http://127.0.0.1:8000/api/v1/space";

const MAP_WIDTH = 1000;
const MAP_HEIGHT = 500;

type RequestState = "idle" | "loading" | "success" | "error";

type EarthMapProps = {
  track: GroundTrackResponse | null;
  currentPoint: GroundTrackPoint | null;
  selectedName: string;
};

const CONTINENT_PATHS = [
  "M90 95 L145 62 L205 67 L246 100 L233 137 L205 151 L194 180 L165 187 L147 218 L116 205 L105 170 L82 143 Z",
  "M215 220 L245 236 L260 280 L248 325 L227 373 L205 403 L188 374 L191 332 L175 293 L189 253 Z",
  "M390 105 L432 82 L474 93 L493 121 L476 146 L444 155 L423 181 L396 162 L382 134 Z",
  "M423 185 L465 169 L498 195 L507 236 L491 275 L478 320 L454 347 L430 322 L415 280 L399 236 Z",
  "M500 102 L554 75 L627 82 L679 106 L742 111 L792 145 L769 181 L714 179 L684 205 L631 196 L604 168 L564 172 L526 143 Z",
  "M680 208 L722 197 L760 223 L771 257 L744 276 L709 265 Z",
  "M785 330 L827 318 L855 342 L842 370 L810 377 L786 356 Z",
];

function EarthMap({
  track,
  currentPoint,
  selectedName,
}: EarthMapProps) {
  const segments = useMemo(() => {
    if (!track) {
      return [];
    }

    return track.segments.length > 0
      ? track.segments.map((segment) => segment.points)
      : splitTrackAtDateline(track.points);
  }, [track]);

  const currentX = currentPoint
    ? ((currentPoint.longitude + 180) / 360) * MAP_WIDTH
    : 0;

  const currentY = currentPoint
    ? ((90 - currentPoint.latitude) / 180) * MAP_HEIGHT
    : 0;

  const startPoint = track?.points[0] ?? null;

  const startX = startPoint
    ? ((startPoint.longitude + 180) / 360) * MAP_WIDTH
    : 0;

  const startY = startPoint
    ? ((90 - startPoint.latitude) / 180) * MAP_HEIGHT
    : 0;

  return (
    <div
      className={styles.mapFrame}
      role="img"
      aria-label={
        track
          ? `Earth ground track for ${selectedName}`
          : "Earth map waiting for satellite tracking data"
      }
    >
      <div className={styles.mapTopline}>
        <span>EARTH / EQUIRECTANGULAR VIEW</span>
        <span>WGS84 GEODETIC</span>
      </div>

      <svg
        className={styles.earthSvg}
        viewBox={`0 0 ${MAP_WIDTH} ${MAP_HEIGHT}`}
        preserveAspectRatio="xMidYMid meet"
        aria-hidden="true"
      >
        <defs>
          <linearGradient id="earth-ocean" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#0b2c46" />
            <stop offset="55%" stopColor="#09243b" />
            <stop offset="100%" stopColor="#061728" />
          </linearGradient>

          <linearGradient id="earth-land" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#4b8b7a" />
            <stop offset="100%" stopColor="#245c56" />
          </linearGradient>

          <filter id="satellite-glow">
            <feGaussianBlur stdDeviation="7" result="blur" />
            <feMerge>
              <feMergeNode in="blur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>

          <clipPath id="earth-map-clip">
            <rect
              x="0"
              y="0"
              width={MAP_WIDTH}
              height={MAP_HEIGHT}
              rx="12"
            />
          </clipPath>
        </defs>

        <g clipPath="url(#earth-map-clip)">
          <rect
            width={MAP_WIDTH}
            height={MAP_HEIGHT}
            fill="url(#earth-ocean)"
          />

          {Array.from({ length: 11 }, (_, index) => {
            const y = (MAP_HEIGHT / 10) * index;

            return (
              <line
                key={`latitude-${index}`}
                x1="0"
                x2={MAP_WIDTH}
                y1={y}
                y2={y}
                stroke="#8fb7d2"
                strokeOpacity="0.16"
                strokeDasharray="5 8"
              />
            );
          })}

          {Array.from({ length: 13 }, (_, index) => {
            const x = (MAP_WIDTH / 12) * index;

            return (
              <line
                key={`longitude-${index}`}
                x1={x}
                x2={x}
                y1="0"
                y2={MAP_HEIGHT}
                stroke="#8fb7d2"
                strokeOpacity="0.16"
                strokeDasharray="5 8"
              />
            );
          })}

          {CONTINENT_PATHS.map((path, index) => (
            <path
              key={`land-${index}`}
              d={path}
              fill="url(#earth-land)"
              stroke="#8dc4a8"
              strokeOpacity="0.35"
              strokeWidth="2"
              transform={`scale(${MAP_WIDTH / 900}, ${MAP_HEIGHT / 430})`}
            />
          ))}

          <path
            d={`M0 ${MAP_HEIGHT / 2} H${MAP_WIDTH}`}
            stroke="#a5d9f0"
            strokeOpacity="0.2"
            strokeDasharray="4 10"
          />

          {segments.map((segment, index) => {
            const valid = segment.filter(isValidGroundTrackPoint);

            const polyline = valid
              .map((point) => {
                const x = ((point.longitude + 180) / 360) * MAP_WIDTH;
                const y = ((90 - point.latitude) / 180) * MAP_HEIGHT;
                return `${x},${y}`;
              })
              .join(" ");

            if (valid.length < 2) {
              return null;
            }

            return (
              <polyline
                key={`track-${index}`}
                points={polyline}
                fill="none"
                stroke="#60d7ff"
                strokeWidth="3.2"
                strokeLinecap="round"
                strokeLinejoin="round"
                opacity="0.95"
              />
            );
          })}

          {startPoint && (
            <g>
              <circle
                cx={startX}
                cy={startY}
                r="7"
                fill="#f6c76a"
                stroke="#fff1c6"
                strokeWidth="2"
              />
              <text
                x={Math.min(startX + 12, MAP_WIDTH - 65)}
                y={Math.max(startY - 12, 18)}
                fill="#f6d995"
                fontSize="15"
                fontWeight="700"
              >
                START
              </text>
            </g>
          )}

          {currentPoint && (
            <g filter="url(#satellite-glow)">
              <circle
                cx={currentX}
                cy={currentY}
                r="14"
                fill="#65e5ff"
                fillOpacity="0.16"
              />
              <circle
                cx={currentX}
                cy={currentY}
                r="6"
                fill="#e5fbff"
                stroke="#60d7ff"
                strokeWidth="3"
              />
              <path
                d={`M${currentX - 13} ${currentY} H${currentX + 13} M${currentX} ${currentY - 13} V${currentY + 13}`}
                stroke="#d9f8ff"
                strokeWidth="1.5"
              />
            </g>
          )}

          <text x="16" y="25" fill="#b8d7e9" fontSize="13">
            90° N
          </text>
          <text x="16" y={MAP_HEIGHT / 2 - 8} fill="#b8d7e9" fontSize="13">
            0°
          </text>
          <text x="16" y={MAP_HEIGHT - 12} fill="#b8d7e9" fontSize="13">
            90° S
          </text>
          <text x="10" y={MAP_HEIGHT - 34} fill="#b8d7e9" fontSize="12">
            180° W
          </text>
          <text
            x={MAP_WIDTH / 2 - 15}
            y={MAP_HEIGHT - 34}
            fill="#b8d7e9"
            fontSize="12"
          >
            0°
          </text>
          <text
            x={MAP_WIDTH - 75}
            y={MAP_HEIGHT - 34}
            fill="#b8d7e9"
            fontSize="12"
          >
            180° E
          </text>
        </g>
      </svg>

      {!track && (
        <div className={styles.mapEmpty}>
          <div className={styles.emptyOrb}>
            <span />
          </div>
          <strong>Awaiting orbital data</strong>
          <p>Load a satellite ground track to render its trajectory.</p>
        </div>
      )}

      <div className={styles.mapLegend}>
        <span><i className={styles.legendTrack} /> Ground track</span>
        <span><i className={styles.legendCurrent} /> Current position</span>
        <span><i className={styles.legendStart} /> Start point</span>
      </div>
    </div>
  );
}

function MetricCard({
  label,
  value,
  detail,
}: {
  label: string;
  value: string;
  detail?: string;
}) {
  return (
    <div className={styles.metricCard}>
      <span className={styles.metricLabel}>{label}</span>
      <strong className={styles.metricValue}>{value}</strong>
      {detail && <span className={styles.metricDetail}>{detail}</span>}
    </div>
  );
}

function ErrorMessage({
  message,
  onDismiss,
}: {
  message: string;
  onDismiss: () => void;
}) {
  return (
    <div className={styles.errorBanner} role="alert">
      <div>
        <strong>Request failed</strong>
        <p>{message}</p>
      </div>
      <button type="button" onClick={onDismiss} aria-label="Dismiss error">
        ×
      </button>
    </div>
  );
}

export default function SpaceOrbitWorkspace() {
  const [apiBase, setApiBase] = useState(DEFAULT_API_BASE);
  const [catalog, setCatalog] = useState<SatelliteCatalogItem[]>([]);
  const [catalogState, setCatalogState] = useState<RequestState>("idle");
  const [catalogError, setCatalogError] = useState<string | null>(null);

  const [noradInput, setNoradInput] = useState("25544");
  const [selectedNorad, setSelectedNorad] = useState<number | null>(null);

  const [durationMinutes, setDurationMinutes] = useState(90);
  const [stepSeconds, setStepSeconds] = useState(60);

  const [track, setTrack] = useState<GroundTrackResponse | null>(null);
  const [state, setState] = useState<TrackingState | null>(null);
  const [trackState, setTrackState] = useState<RequestState>("idle");
  const [trackError, setTrackError] = useState<string | null>(null);

  const [playbackIndex, setPlaybackIndex] = useState(0);
  const [playbackStatus, setPlaybackStatus] = useState<
    "idle" | "playing" | "paused" | "complete"
  >("idle");
  const [playbackSpeed, setPlaybackSpeed] = useState(1);

  const [showLimitations, setShowLimitations] = useState(false);
  const [showApiSettings, setShowApiSettings] = useState(false);

  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const points = useMemo(
    () => track?.points ?? [],
    [track],
  );

  const currentPoint = useMemo(
    () => getTrackPointAt(points, playbackIndex),
    [points, playbackIndex],
  );

  const currentProgress = getTrackProgress(
    playbackIndex,
    points.length,
  );

  const currentElapsed = currentPoint && points.length > 0
    ? Math.max(
        0,
        (
          new Date(currentPoint.timestamp).getTime() -
          new Date(points[0].timestamp).getTime()
        ) / 1000,
      )
    : 0;

  const currentName =
    track?.name ??
    state?.name ??
    catalog.find((item) => item.norad_id === selectedNorad)?.name ??
    "Satellite";

  const stopPlayback = useCallback(() => {
    if (timerRef.current !== null) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }

    setPlaybackStatus("paused");
  }, []);

  const requestJson = useCallback(
    async <T,>(path: string, signal?: AbortSignal): Promise<T> => {
      const base = safeBaseUrl(apiBase);

      if (!base) {
        throw new Error("Enter a valid backend API base URL.");
      }

      const response = await fetch(`${base}${path}`, {
        method: "GET",
        headers: {
          Accept: "application/json",
        },
        cache: "no-store",
        signal,
      });

      if (!response.ok) {
        let message = `HTTP ${response.status}`;

        try {
          const body: unknown = await response.json();

          if (
            typeof body === "object" &&
            body !== null &&
            "detail" in body
          ) {
            const detail = (body as { detail?: unknown }).detail;

            if (typeof detail === "string") {
              message = detail;
            }
          }
        } catch {
          // Keep the HTTP status as the error message.
        }

        throw new Error(message);
      }

      return (await response.json()) as T;
    },
    [apiBase],
  );

  const loadCatalog = useCallback(
    async (signal?: AbortSignal) => {
      setCatalogState("loading");
      setCatalogError(null);

      try {
        const result = await requestJson<SatelliteCatalogResponse>(
          "/tracking/catalog?limit=100",
          signal,
        );

        if (!Array.isArray(result.items)) {
          throw new Error("The backend returned an invalid satellite catalogue.");
        }

        const validItems = result.items.filter(
          (item) =>
            Number.isSafeInteger(item.norad_id) &&
            item.norad_id > 0 &&
            typeof item.name === "string",
        );

        setCatalog(validItems);
        setCatalogState("success");

        if (
          selectedNorad === null &&
          validItems.length > 0
        ) {
          setNoradInput(String(validItems[0].norad_id));
        }
      } catch (error) {
        if (error instanceof DOMException && error.name === "AbortError") {
          return;
        }

        const message =
          error instanceof Error ? error.message : "Unknown catalogue error.";

        setCatalogError(message);
        setCatalogState("error");
      }
    },
    [requestJson, selectedNorad],
  );

  useEffect(() => {
    const controller = new AbortController();

    void loadCatalog(controller.signal);

    return () => controller.abort();
  }, [loadCatalog]);

  useEffect(() => {
    return () => {
      if (timerRef.current !== null) {
        clearInterval(timerRef.current);
      }
    };
  }, []);

  const loadGroundTrack = useCallback(async () => {
    const trimmed = noradInput.trim();

    if (!/^\d+$/.test(trimmed) || Number(trimmed) <= 0) {
      setTrackError("Enter a valid positive NORAD catalogue ID.");
      return;
    }

    const noradId = Number(trimmed);

    setSelectedNorad(noradId);
    setTrackState("loading");
    setTrackError(null);
    setTrack(null);
    setState(null);
    setPlaybackIndex(0);
    setPlaybackStatus("idle");

    if (timerRef.current !== null) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }

    try {
      const [trackResult, stateResult] = await Promise.all([
        requestJson<GroundTrackResponse>(
          `/tracking/${noradId}/ground-track?duration_minutes=${durationMinutes}&step_seconds=${stepSeconds}`,
        ),
        requestJson<TrackingState>(
          `/tracking/${noradId}/state`,
        ),
      ]);

      if (!Array.isArray(trackResult.points) || trackResult.points.length === 0) {
        throw new Error("The backend returned an empty ground track.");
      }

      const validPoints = trackResult.points.filter(isValidGroundTrackPoint);

      if (validPoints.length === 0) {
        throw new Error("The backend returned no valid ground-track coordinates.");
      }

      setTrack(trackResult);
      setState(stateResult);
      setTrackState("success");
      setPlaybackIndex(0);
    } catch (error) {
      const message =
        error instanceof Error ? error.message : "Unknown tracking error.";

      setTrackError(message);
      setTrackState("error");
    }
  }, [
    noradInput,
    durationMinutes,
    stepSeconds,
    requestJson,
  ]);

  const play = useCallback(() => {
    if (points.length < 2) {
      return;
    }

    if (playbackIndex >= points.length - 1) {
      setPlaybackIndex(0);
    }

    setPlaybackStatus("playing");
  }, [points.length, playbackIndex]);

  const pause = useCallback(() => {
    stopPlayback();
  }, [stopPlayback]);

  const reset = useCallback(() => {
    if (timerRef.current !== null) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }

    setPlaybackIndex(0);
    setPlaybackStatus("idle");
  }, []);

  useEffect(() => {
    if (playbackStatus !== "playing" || points.length < 2) {
      if (timerRef.current !== null) {
        clearInterval(timerRef.current);
        timerRef.current = null;
      }

      return;
    }

    const intervalMs = Math.max(80, 1000 / playbackSpeed);

    timerRef.current = setInterval(() => {
      setPlaybackIndex((previous) => {
        const next = previous + 1;

        if (next >= points.length - 1) {
          if (timerRef.current !== null) {
            clearInterval(timerRef.current);
            timerRef.current = null;
          }

          setPlaybackStatus("complete");
          return points.length - 1;
        }

        return next;
      });
    }, intervalMs);

    return () => {
      if (timerRef.current !== null) {
        clearInterval(timerRef.current);
        timerRef.current = null;
      }
    };
  }, [playbackStatus, playbackSpeed, points.length]);
const handleSliderChange = (value: number) => {
    if (timerRef.current !== null) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }

    setPlaybackIndex(value);
    setPlaybackStatus("paused");
  };

  const healthLabel =
    catalogState === "success"
      ? "Catalogue connected"
      : catalogState === "loading"
        ? "Connecting"
        : catalogState === "error"
          ? "Connection error"
          : "Not checked";

  return (
    <main className={styles.page}>
      <div className={styles.backgroundGrid} />

      <div className={styles.container}>
        <header className={styles.header}>
          <div>
            <div className={styles.eyebrow}>
              ASTROGUARD / SPACE INTELLIGENCE / ORBITAL SYSTEMS
            </div>
            <h1>Orbital Mission Control</h1>
            <p>
              Satellite propagation, ground-track visualisation and
              time-based orbital playback.
            </p>
          </div>

          <div className={styles.headerStatus}>
            <span className={styles.statusDot} />
            <span>{healthLabel}</span>
          </div>
        </header>

        <section className={styles.controlPanel}>
          <div className={styles.panelHeading}>
            <div>
              <span className={styles.sectionEyebrow}>TRACKING CONFIGURATION</span>
              <h2>Satellite selection</h2>
            </div>

            <button
              type="button"
              className={styles.secondaryButton}
              onClick={() => setShowApiSettings((value) => !value)}
            >
              API settings
            </button>
          </div>

          {showApiSettings && (
            <div className={styles.apiSettings}>
              <label htmlFor="space-api-base">Backend API base URL</label>
              <input
                id="space-api-base"
                type="url"
                value={apiBase}
                onChange={(event) => setApiBase(event.target.value)}
                placeholder="http://127.0.0.1:8000/api/v1/space"
              />
              <p>
                Expected base route includes the existing Phase 8 space router.
                Do not enter API keys or credentials here.
              </p>
            </div>
          )}

          <div className={styles.controlGrid}>
            <div className={styles.field}>
              <label htmlFor="satellite-select">Catalogue satellite</label>
              <select
                id="satellite-select"
                value={
                  catalog.some((item) => item.norad_id === Number(noradInput))
                    ? noradInput
                    : ""
                }
                onChange={(event) => {
                  if (event.target.value) {
                    setNoradInput(event.target.value);
                  }
                }}
              >
                <option value="">Choose from catalogue</option>
                {catalog.map((item) => (
                  <option
                    key={item.norad_id}
                    value={String(item.norad_id)}
                  >
                    {item.name} — NORAD {item.norad_id}
                  </option>
                ))}
              </select>
            </div>

            <div className={styles.field}>
              <label htmlFor="norad-id">NORAD ID</label>
              <input
                id="norad-id"
                inputMode="numeric"
                value={noradInput}
                onChange={(event) => setNoradInput(event.target.value)}
                placeholder="25544"
              />
            </div>

            <div className={styles.field}>
              <label htmlFor="track-duration">Prediction window</label>
              <select
                id="track-duration"
                value={durationMinutes}
                onChange={(event) => setDurationMinutes(Number(event.target.value))}
              >
                <option value={30}>30 minutes</option>
                <option value={60}>60 minutes</option>
                <option value={90}>90 minutes</option>
                <option value={180}>3 hours</option>
                <option value={360}>6 hours</option>
                <option value={720}>12 hours</option>
                <option value={1440}>24 hours</option>
              </select>
            </div>

            <div className={styles.field}>
              <label htmlFor="track-resolution">Sampling interval</label>
              <select
                id="track-resolution"
                value={stepSeconds}
                onChange={(event) => setStepSeconds(Number(event.target.value))}
              >
                <option value={10}>10 seconds</option>
                <option value={30}>30 seconds</option>
                <option value={60}>60 seconds</option>
                <option value={120}>2 minutes</option>
                <option value={300}>5 minutes</option>
                <option value={600}>10 minutes</option>
              </select>
            </div>
          </div>

          <div className={styles.controlFooter}>
            <div className={styles.catalogMeta}>
              <span className={styles.smallDot} />
              {catalogState === "success"
                ? `${catalog.length} catalogue records loaded`
                : catalogState === "loading"
                  ? "Loading catalogue..."
                  : "Catalogue unavailable"}
            </div>

            <div className={styles.actionGroup}>
              <button
                type="button"
                className={styles.secondaryButton}
                onClick={() => void loadCatalog()}
                disabled={catalogState === "loading"}
              >
                Refresh catalogue
              </button>

              <button
                type="button"
                className={styles.primaryButton}
                onClick={() => void loadGroundTrack()}
                disabled={trackState === "loading"}
              >
                {trackState === "loading" ? "Calculating..." : "Load ground track"}
              </button>
            </div>
          </div>

          {catalogError && (
            <div className={styles.inlineWarning}>
              Catalogue: {catalogError}
            </div>
          )}
        </section>

        {trackError && (
          <ErrorMessage
            message={trackError}
            onDismiss={() => setTrackError(null)}
          />
        )}

        <section className={styles.mapSection}>
          <div className={styles.sectionHeader}>
            <div>
              <span className={styles.sectionEyebrow}>LIVE ORBITAL VIEW</span>
              <h2>{currentName}</h2>
              <p>
                {selectedNorad
                  ? `NORAD catalogue number ${selectedNorad}`
                  : "Select a satellite to begin"}
              </p>
            </div>

            <div className={styles.trackStatus}>
              <span
                className={
                  trackState === "success"
                    ? styles.statusDot
                    : styles.statusDotMuted
                }
              />
              {trackState === "success"
                ? "Track loaded"
                : trackState === "loading"
                  ? "Propagating"
                  : trackState === "error"
                    ? "Track error"
                    : "Awaiting data"}
            </div>
          </div>

          <EarthMap
            track={track}
            currentPoint={currentPoint}
            selectedName={currentName}
          />
        </section>

        <section className={styles.metricsGrid}>
          <MetricCard
            label="ALTITUDE"
            value={currentPoint ? formatAltitude(currentPoint.altitude_km) : "—"}
            detail="WGS84 ellipsoidal height"
          />
          <MetricCard
            label="LATITUDE"
            value={
              currentPoint
                ? formatCoordinate(currentPoint.latitude, "lat")
                : "—"
            }
            detail="Geodetic latitude"
          />
          <MetricCard
            label="LONGITUDE"
            value={
              currentPoint
                ? formatCoordinate(currentPoint.longitude, "lon")
                : "—"
            }
            detail="Geodetic longitude"
          />
          <MetricCard
            label="TRACK POINTS"
            value={track ? String(track.point_count) : "—"}
            detail={track ? `${track.step_seconds}s sampling` : "No track loaded"}
          />
        </section>

        <section className={styles.playbackPanel}>
          <div className={styles.panelHeading}>
            <div>
              <span className={styles.sectionEyebrow}>TEMPORAL SIMULATION</span>
              <h2>Orbit playback</h2>
            </div>
            <span className={styles.playbackBadge}>
              {playbackStatus.toUpperCase()}
            </span>
          </div>

          <div className={styles.timelineHeader}>
            <span>
              {points.length > 0
                ? formatTimestamp(points[0].timestamp)
                : "Start time unavailable"}
            </span>
            <strong>{Math.round(currentProgress * 100)}%</strong>
            <span>
              {points.length > 0
                ? formatTimestamp(points[points.length - 1].timestamp)
                : "End time unavailable"}
            </span>
          </div>

          <input
            className={styles.timeline}
            type="range"
            min={0}
            max={Math.max(points.length - 1, 0)}
            step={1}
            value={Math.min(playbackIndex, Math.max(points.length - 1, 0))}
            onChange={(event) => handleSliderChange(Number(event.target.value))}
            disabled={points.length === 0}
            aria-label="Orbit playback timeline"
          />

          <div className={styles.playbackControls}>
            <div className={styles.actionGroup}>
              <button
                type="button"
                className={styles.primaryButton}
                onClick={play}
                disabled={points.length < 2 || playbackStatus === "playing"}
              >
                Play
              </button>
              <button
                type="button"
                className={styles.secondaryButton}
                onClick={pause}
                disabled={playbackStatus !== "playing"}
              >
                Pause
              </button>
              <button
                type="button"
                className={styles.secondaryButton}
                onClick={reset}
                disabled={points.length === 0}
              >
                Reset
              </button>
            </div>

            <div className={styles.speedControl}>
              <label htmlFor="playback-speed">Playback speed</label>
              <select
                id="playback-speed"
                value={playbackSpeed}
                onChange={(event) => setPlaybackSpeed(Number(event.target.value))}
              >
                <option value={0.5}>0.5×</option>
                <option value={1}>1×</option>
                <option value={2}>2×</option>
                <option value={4}>4×</option>
                <option value={8}>8×</option>
              </select>
            </div>
          </div>

          <div className={styles.playbackMeta}>
            <span>Elapsed simulation time: {Math.floor(currentElapsed)} sec</span>
            <span>
              Point {points.length > 0 ? playbackIndex + 1 : 0} / {points.length}
            </span>
            <span>
              {currentPoint
                ? formatTimestamp(currentPoint.timestamp)
                : "No simulation time"}
            </span>
          </div>
        </section>

        <section className={styles.detailsGrid}>
          <div className={styles.detailPanel}>
            <span className={styles.sectionEyebrow}>PROPAGATION DETAILS</span>
            <h3>Tracking metadata</h3>

            <dl className={styles.metadataList}>
              <div>
                <dt>Satellite</dt>
                <dd>{currentName}</dd>
              </div>
              <div>
                <dt>NORAD ID</dt>
                <dd>{selectedNorad ?? "—"}</dd>
              </div>
              <div>
                <dt>Propagator</dt>
                <dd>SGP4</dd>
              </div>
              <div>
                <dt>Coordinate output</dt>
                <dd>WGS84 / approximate ECEF</dd>
              </div>
              <div>
                <dt>State source</dt>
                <dd>{state?.source ?? "TLE provider"}</dd>
              </div>
              <div>
                <dt>State timestamp</dt>
                <dd>{state ? formatTimestamp(state.timestamp) : "—"}</dd>
              </div>
              <div>
                <dt>TLE epoch</dt>
                <dd>{state?.tle_epoch ? formatTimestamp(state.tle_epoch) : "—"}</dd>
              </div>
              <div>
                <dt>SGP4 error code</dt>
                <dd>{state?.sgp4_error ?? "—"}</dd>
              </div>
            </dl>
          </div>

          <div className={styles.detailPanel}>
            <span className={styles.sectionEyebrow}>MODEL TRANSPARENCY</span>
            <h3>Coordinate limitations</h3>

            <p className={styles.modelDescription}>
              The current implementation uses SGP4 propagation and an
              approximate GMST rotation from TEME to ECEF. It is designed for
              visualisation and exploratory analysis.
            </p>

            <button
              type="button"
              className={styles.textButton}
              onClick={() => setShowLimitations((value) => !value)}
            >
              {showLimitations ? "Hide limitations" : "View limitations"}
            </button>

            {showLimitations && (
              <ul className={styles.limitationList}>
                {(track?.limitations ?? [
                  "TLE quality and age affect propagation accuracy.",
                  "No IAU Earth Orientation Parameters are applied.",
                  "No UT1 or polar-motion correction is applied.",
                  "Discrete samples do not represent a continuous trajectory.",
                ]).map((limitation, index) => (
                  <li key={`limitation-${index}`}>{limitation}</li>
                ))}
              </ul>
            )}
          </div>
        </section>

        <footer className={styles.footer}>
          <span>ASTROGUARD SPACE INTELLIGENCE</span>
          <span>ORBITAL VISUALISATION / PART 2</span>
        </footer>
      </div>
    </main>
  );
}
