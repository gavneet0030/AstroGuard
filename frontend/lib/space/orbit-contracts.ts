// ASTROGUARD_PHASE8_PART2
// Typed contracts and deterministic helpers for orbit visualisation.

export type Vector3 = {
  x: number;
  y: number;
  z: number;
};

export type SatelliteCatalogItem = {
  norad_id: number;
  name: string;
  source?: string;
  tle_epoch?: string | null;
};

export type SatelliteCatalogResponse = {
  count: number;
  items: SatelliteCatalogItem[];
};

export type TrackingState = {
  norad_id: number;
  name: string;
  timestamp: string;
  frame: string;
  latitude: number;
  longitude: number;
  altitude_km: number;
  position_teme_km: Vector3;
  position_ecef_km: Vector3;
  velocity_teme_km_s: Vector3;
  velocity_ecef_km_s: Vector3;
  source: string;
  tle_epoch?: string | null;
  sgp4_error: number;
};

export type GroundTrackPoint = {
  timestamp: string;
  latitude: number;
  longitude: number;
  altitude_km: number;
  position_ecef_km: Vector3;
};

export type GroundTrackSegment = {
  segment_index: number;
  points: GroundTrackPoint[];
};

export type GroundTrackResponse = {
  norad_id: number;
  name: string;
  generated_at: string;
  start_time: string;
  end_time: string;
  duration_minutes: number;
  step_seconds: number;
  point_count: number;
  frame: string;
  method: string;
  limitations: string[];
  points: GroundTrackPoint[];
  segments: GroundTrackSegment[];
};

export type TrackingHealthResponse = {
  status: string;
  engine: string;
  propagator: string;
  coordinate_model: string;
  history_capacity_per_satellite: number;
  history_satellite_count: number;
};

export type ApiError = {
  message: string;
  status?: number;
};

export type MapCoordinate = {
  x: number;
  y: number;
};

export type PlaybackStatus = "idle" | "playing" | "paused" | "complete";

export function clamp(value: number, minimum: number, maximum: number): number {
  return Math.min(maximum, Math.max(minimum, value));
}

export function normaliseLongitude(longitude: number): number {
  return ((longitude + 180) % 360 + 360) % 360 - 180;
}

export function projectEquirectangular(
  latitude: number,
  longitude: number,
  width: number,
  height: number,
): MapCoordinate {
  const safeLatitude = clamp(latitude, -90, 90);
  const safeLongitude = normaliseLongitude(longitude);

  return {
    x: ((safeLongitude + 180) / 360) * width,
    y: ((90 - safeLatitude) / 180) * height,
  };
}

export function formatCoordinate(value: number, suffix: "lat" | "lon"): string {
  const absolute = Math.abs(value);
  const direction =
    suffix === "lat"
      ? value >= 0
        ? "N"
        : "S"
      : value >= 0
        ? "E"
        : "W";

  return `${absolute.toFixed(3)}° ${direction}`;
}

export function formatAltitude(value: number): string {
  if (!Number.isFinite(value)) {
    return "—";
  }

  return `${value.toFixed(1)} km`;
}

export function formatTimestamp(value: string): string {
  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return "Invalid timestamp";
  }

  return date.toLocaleString();
}

export function formatDuration(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds < 0) {
    return "—";
  }

  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  const remainingSeconds = Math.floor(seconds % 60);

  if (hours > 0) {
    return `${hours}h ${minutes}m`;
  }

  if (minutes > 0) {
    return `${minutes}m ${remainingSeconds}s`;
  }

  return `${remainingSeconds}s`;
}

export function isValidGroundTrackPoint(
  point: GroundTrackPoint,
): boolean {
  return (
    Number.isFinite(point.latitude) &&
    point.latitude >= -90 &&
    point.latitude <= 90 &&
    Number.isFinite(point.longitude) &&
    point.longitude >= -180 &&
    point.longitude <= 180 &&
    Number.isFinite(point.altitude_km)
  );
}

export function getTrackProgress(
  index: number,
  total: number,
): number {
  if (total <= 1) {
    return 0;
  }

  return clamp(index / (total - 1), 0, 1);
}

export function getTrackPointAt(
  points: GroundTrackPoint[],
  index: number,
): GroundTrackPoint | null {
  if (points.length === 0) {
    return null;
  }

  const safeIndex = Math.floor(clamp(index, 0, points.length - 1));
  return points[safeIndex] ?? null;
}

export function estimateTrackElapsedSeconds(
  points: GroundTrackPoint[],
  index: number,
): number {
  if (points.length < 2) {
    return 0;
  }

  const first = new Date(points[0].timestamp).getTime();
  const current = new Date(
    getTrackPointAt(points, index)?.timestamp ?? points[0].timestamp,
  ).getTime();

  if (!Number.isFinite(first) || !Number.isFinite(current)) {
    return 0;
  }

  return Math.max(0, (current - first) / 1000);
}

export function buildPolyline(
  points: GroundTrackPoint[],
  width: number,
  height: number,
): string {
  return points
    .filter(isValidGroundTrackPoint)
    .map((point) => {
      const projected = projectEquirectangular(
        point.latitude,
        point.longitude,
        width,
        height,
      );

      return `${projected.x.toFixed(2)},${projected.y.toFixed(2)}`;
    })
    .join(" ");
}

export function splitTrackAtDateline(
  points: GroundTrackPoint[],
): GroundTrackPoint[][] {
  if (points.length === 0) {
    return [];
  }

  const segments: GroundTrackPoint[][] = [];
  let current: GroundTrackPoint[] = [points[0]];

  for (let index = 1; index < points.length; index += 1) {
    const previous = points[index - 1];
    const next = points[index];

    if (Math.abs(next.longitude - previous.longitude) > 180) {
      if (current.length > 0) {
        segments.push(current);
      }

      current = [next];
    } else {
      current.push(next);
    }
  }

  if (current.length > 0) {
    segments.push(current);
  }

  return segments;
}

export function safeBaseUrl(value: string): string {
  return value.trim().replace(/\/+$/, "");
}

export function isValidNoradId(value: string): boolean {
  if (!/^\d+$/.test(value.trim())) {
    return false;
  }

  const parsed = Number(value);

  return Number.isSafeInteger(parsed) && parsed > 0;
}