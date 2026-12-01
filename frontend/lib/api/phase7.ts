import { API_BASE_URL } from "./config";
import {
  normalizeArray,
  normalizeInferenceEvent,
  normalizeMlManifest,
  normalizeMlStatus,
  normalizeModelArtifact,
  normalizeTelemetryRecord,
  buildQuery
} from "./phase7-contracts.mjs";
import type {
  InferenceEvent,
  MlManifest,
  MlStatus,
  ModelArtifact,
  TelemetryRecord
} from "./phase7-contracts.mjs";

export class Phase7ApiError extends Error {
  readonly status: number | null;
  readonly endpoint: string;
  readonly payload: unknown;

  constructor(
    message: string,
    endpoint: string,
    status: number | null = null,
    payload: unknown = null
  ) {
    super(message);
    this.name = "Phase7ApiError";
    this.status = status;
    this.endpoint = endpoint;
    this.payload = payload;
  }
}

export interface Phase7RequestOptions {
  signal?: AbortSignal;
  timeoutMs?: number;
}

const DEFAULT_TIMEOUT_MS = 8000;
const MAX_RESPONSE_BYTES = 5_000_000;

async function requestJson<T>(
  endpoint: string,
  options: Phase7RequestOptions = {}
): Promise<T> {
  const controller = new AbortController();
  const timeoutMs = Math.max(1000, options.timeoutMs ?? DEFAULT_TIMEOUT_MS);
  const timeout = setTimeout(() => controller.abort(), timeoutMs);
  const abortFromCaller = () => controller.abort();

  if (options.signal) {
    if (options.signal.aborted) controller.abort();
    else options.signal.addEventListener("abort", abortFromCaller, { once: true });
  }

  try {
    const response = await fetch(`${API_BASE_URL}${endpoint}`, {
      method: "GET",
      headers: {
        Accept: "application/json"
      },
      cache: "no-store",
      credentials: "omit",
      signal: controller.signal
    });

    const contentLength = Number(response.headers.get("content-length") ?? "0");
    if (Number.isFinite(contentLength) && contentLength > MAX_RESPONSE_BYTES) {
      throw new Phase7ApiError(
        "Backend response exceeded the configured safety limit.",
        endpoint,
        response.status
      );
    }

    const raw = await response.text();
    if (raw.length > MAX_RESPONSE_BYTES) {
      throw new Phase7ApiError(
        "Backend response exceeded the configured safety limit.",
        endpoint,
        response.status
      );
    }

    let payload: unknown = null;
    if (raw.trim()) {
      try {
        payload = JSON.parse(raw) as unknown;
      } catch {
        throw new Phase7ApiError(
          "Backend returned a non-JSON response.",
          endpoint,
          response.status,
          raw.slice(0, 500)
        );
      }
    }

    if (!response.ok) {
      const detail =
        typeof payload === "object" && payload !== null && "detail" in payload
          ? String((payload as { detail: unknown }).detail)
          : `HTTP ${response.status}`;
      throw new Phase7ApiError(detail, endpoint, response.status, payload);
    }

    return payload as T;
  } catch (error) {
    if (error instanceof Phase7ApiError) throw error;
    if (error instanceof Error && error.name === "AbortError") {
      throw new Phase7ApiError("Request was cancelled or timed out.", endpoint);
    }
    throw new Phase7ApiError(
      error instanceof Error ? error.message : "Network request failed.",
      endpoint
    );
  } finally {
    clearTimeout(timeout);
    options.signal?.removeEventListener("abort", abortFromCaller);
  }
}

function appendQuery(path: string, parameters: {channel?: string; limit?: number}) {
  return `${path}${buildQuery(parameters)}`;
}

export async function fetchTelemetryRecords(
  parameters: { channel?: string; limit?: number; signal?: AbortSignal } = {}
): Promise<TelemetryRecord[]> {
  const payload = await requestJson<unknown>(
    appendQuery("/api/v1/telemetry/records", parameters),
    { signal: parameters.signal }
  );
  return normalizeArray(payload).map(normalizeTelemetryRecord);
}

export async function fetchInferenceEvents(
  parameters: { channel?: string; limit?: number; signal?: AbortSignal } = {}
): Promise<InferenceEvent[]> {
  const payload = await requestJson<unknown>(
    appendQuery("/api/v1/inference/events", parameters),
    { signal: parameters.signal }
  );
  return normalizeArray(payload).map(normalizeInferenceEvent);
}

export async function fetchModelRegistry(
  parameters: { channel?: string; limit?: number; signal?: AbortSignal } = {}
): Promise<ModelArtifact[]> {
  const payload = await requestJson<unknown>(
    appendQuery("/api/v1/models/registry", parameters),
    { signal: parameters.signal }
  );
  return normalizeArray(payload).map(normalizeModelArtifact);
}

export async function fetchMlStatus(
  signal?: AbortSignal
): Promise<MlStatus> {
  const payload = await requestJson<unknown>(
    "/api/v1/ml/status",
    { signal }
  );
  return normalizeMlStatus(payload);
}

export async function fetchMlManifests(
  signal?: AbortSignal
): Promise<MlManifest[]> {
  const payload = await requestJson<unknown>(
    "/api/v1/ml/models",
    { signal }
  );
  return normalizeArray(payload).map(normalizeMlManifest);
}

export async function fetchModelObservatory(signal?: AbortSignal) {
  const [registry, status, manifests] = await Promise.allSettled([
    fetchModelRegistry({ limit: 500, signal }),
    fetchMlStatus(signal),
    fetchMlManifests(signal)
  ]);

  return {
    registry: registry.status === "fulfilled" ? registry.value : [],
    status: status.status === "fulfilled" ? status.value : null,
    manifests: manifests.status === "fulfilled" ? manifests.value : [],
    errors: [
      registry.status === "rejected" ? registry.reason : null,
      status.status === "rejected" ? status.reason : null,
      manifests.status === "rejected" ? manifests.reason : null
    ].filter(Boolean)
  };
}

export function getApiBaseUrl(): string {
  return API_BASE_URL;
}