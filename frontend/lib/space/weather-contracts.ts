export type WeatherRecord = Record<string, unknown>;

export type WeatherProduct = {
  source?: string;
  product?: string;
  fetched_at?: string;
  cached?: boolean;
  record_count?: number;
  records?: WeatherRecord[];
};

export type WeatherObservation = {
  time_tag?: string | null;
  value?: number | null;
  speed_km_s?: number | null;
  density_cm3?: number | null;
  temperature_k?: number | null;
  bt_nt?: number | null;
  bz_gsm_nt?: number | null;
};

export type WeatherObservations = {
  kp?: WeatherObservation;
  solar_wind?: WeatherObservation;
  magnetic_field?: WeatherObservation;
  recent_alert_count?: number;
};

export type WeatherSummary = {
  source?: string;
  generated_at?: string;
  status?: "available" | "partial" | string;
  observations?: WeatherObservations;
  products?: {
    kp?: WeatherProduct;
    plasma?: WeatherProduct;
    mag?: WeatherProduct;
    alerts?: WeatherProduct;
  };
  errors?: Record<string, string>;
  interpretation_note?: string;
};

export type WeatherDashboardState = {
  data: WeatherSummary | null;
  loading: boolean;
  refreshing: boolean;
  error: string | null;
  lastUpdated: string | null;
};

export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export function asWeatherSummary(value: unknown): WeatherSummary | null {
  if (!isRecord(value)) return null;

  const observations = isRecord(value.observations)
    ? value.observations
    : undefined;

  const products = isRecord(value.products)
    ? value.products
    : undefined;

  const errors = isRecord(value.errors)
    ? value.errors
    : undefined;

  return {
    source: typeof value.source === "string" ? value.source : undefined,
    generated_at:
      typeof value.generated_at === "string"
        ? value.generated_at
        : undefined,
    status: typeof value.status === "string" ? value.status : undefined,
    observations: observations as WeatherObservations | undefined,
    products: products as WeatherSummary["products"],
    errors: errors as Record<string, string> | undefined,
    interpretation_note:
      typeof value.interpretation_note === "string"
        ? value.interpretation_note
        : undefined,
  };
}

export function finiteNumber(value: unknown): number | null {
  if (typeof value === "number" && Number.isFinite(value)) return value;

  if (typeof value === "string" && value.trim() !== "") {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : null;
  }

  return null;
}

export function safeText(value: unknown, fallback = "Unavailable"): string {
  if (typeof value === "string" && value.trim() !== "") return value;
  if (typeof value === "number" && Number.isFinite(value)) {
    return String(value);
  }
  return fallback;
}