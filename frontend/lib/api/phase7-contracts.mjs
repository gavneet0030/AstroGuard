export const CHANNELS = Object.freeze(["a-1", "p-1"]);
export const DEFAULT_LIMIT = 100;
export const MAX_LIMIT = 500;

export function isRecord(value) {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export function asRecord(value) {
  return isRecord(value) ? value : {};
}

export function readString(value, fallback = "") {
  if (typeof value !== "string") return fallback;
  const result = value.trim();
  return result.length ? result : fallback;
}

export function readFiniteNumber(value, fallback = null) {
  if (typeof value === "number" && Number.isFinite(value)) return value;
  if (typeof value === "string" && value.trim()) {
    const parsed = Number(value);
    if (Number.isFinite(parsed)) return parsed;
  }
  return fallback;
}

export function readBoolean(value, fallback = false) {
  return typeof value === "boolean" ? value : fallback;
}

export function normalizeChannel(value) {
  return CHANNELS.includes(value) ? value : null;
}

export function normalizeLimit(value, fallback = DEFAULT_LIMIT) {
  const parsed = readFiniteNumber(value, fallback);
  if (parsed === null) return fallback;
  return Math.max(1, Math.min(MAX_LIMIT, Math.floor(parsed)));
}

export function normalizeTimestamp(value) {
  const candidate = readString(value);
  if (!candidate) return null;
  const datePrefix = candidate.match(/^(\d{4})-(\d{2})-(\d{2})T/);
  if (datePrefix) {
    const year = Number(datePrefix[1]);
    const month = Number(datePrefix[2]);
    const day = Number(datePrefix[3]);
    const calendarDate = new Date(Date.UTC(year, month - 1, day));
    if (
      calendarDate.getUTCFullYear() !== year ||
      calendarDate.getUTCMonth() !== month - 1 ||
      calendarDate.getUTCDate() !== day
    ) return null;
  }
  const timestamp = Date.parse(candidate);
  if (!Number.isFinite(timestamp)) return null;
  return new Date(timestamp).toISOString();
}

export function formatTimestamp(value) {
  const normalized = normalizeTimestamp(value);
  if (!normalized) return "Unknown";
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "medium"
  }).format(new Date(normalized));
}

export function normalizeTelemetryRecord(value) {
  const record = asRecord(value);
  const payload = asRecord(record.payload);
  return {
    id: readString(record.id, "unknown"),
    channel: readString(record.channel, "unknown"),
    eventTimestamp: normalizeTimestamp(record.event_timestamp),
    source: readString(record.source, "unspecified"),
    payload,
    createdAt: normalizeTimestamp(record.created_at)
  };
}

export function normalizeInferenceEvent(value) {
  const record = asRecord(value);
  const prediction = readFiniteNumber(record.prediction, null);
  const score = readFiniteNumber(record.anomaly_score, null);
  return {
    id: readString(record.id, "unknown"),
    channel: readString(record.channel, "unknown"),
    modelName: readString(record.model_name, "unknown"),
    modelVersion: readString(record.model_version, "unversioned"),
    prediction,
    anomalyScore: score,
    inputFingerprint: readString(record.input_fingerprint, ""),
    createdAt: normalizeTimestamp(record.created_at),
    isFlagged: prediction === 1
  };
}

export function normalizeModelArtifact(value) {
  const record = asRecord(value);
  return {
    id: readString(record.id, "unknown"),
    channel: readString(record.channel, "unknown"),
    modelName: readString(record.model_name, "unknown"),
    version: readString(record.version, "unknown"),
    artifactPath: readString(record.artifact_path, ""),
    checksum: readString(record.checksum_sha256, ""),
    metadata: asRecord(record.metadata_json),
    isActive: readBoolean(record.is_active, false),
    createdAt: normalizeTimestamp(record.created_at)
  };
}

export function normalizeMlStatus(value) {
  const record = asRecord(value);
  const models = Array.isArray(record.models)
    ? record.models.filter((item) => typeof item === "string")
    : [];
  return {
    status: readString(record.status, "unknown"),
    models
  };
}

export function normalizeMlManifest(value) {
  const record = asRecord(value);
  return {
    channel: readString(record.channel, "unknown"),
    modelName: readString(record.model_name ?? record.name, "unknown"),
    version: readString(record.version, "unknown"),
    artifactPath: readString(record.artifact_path, ""),
    checksum: readString(record.checksum_sha256, ""),
    metadata: asRecord(record.metadata_json ?? record.metadata)
  };
}

export function normalizeArray(payload) {
  if (Array.isArray(payload)) return payload;
  if (isRecord(payload) && Array.isArray(payload.items)) return payload.items;
  return [];
}

export function summarizeTelemetry(records) {
  const channels = new Set();
  let latestTimestamp = null;
  for (const record of records) {
    if (record.channel && record.channel !== "unknown") channels.add(record.channel);
    if (record.eventTimestamp) {
      const candidate = Date.parse(record.eventTimestamp);
      const latest = latestTimestamp ? Date.parse(latestTimestamp) : -Infinity;
      if (Number.isFinite(candidate) && candidate > latest) {
        latestTimestamp = record.eventTimestamp;
      }
    }
  }
  return {
    total: records.length,
    channels: channels.size,
    latestTimestamp
  };
}

export function summarizeInferenceEvents(events) {
  const flagged = events.filter((event) => event.isFlagged);
  const predictions = events.filter((event) => event.prediction !== null);
  const averageScoreValues = events
    .map((event) => event.anomalyScore)
    .filter((value) => typeof value === "number" && Number.isFinite(value));
  const averageScore = averageScoreValues.length
    ? averageScoreValues.reduce((sum, value) => sum + value, 0) / averageScoreValues.length
    : null;
  return {
    total: events.length,
    flagged: flagged.length,
    unflagged: events.length - flagged.length,
    predictionCoverage: events.length ? predictions.length / events.length : 0,
    averageScore
  };
}

export function summarizeModels(models) {
  return {
    total: models.length,
    active: models.filter((model) => model.isActive).length,
    inactive: models.filter((model) => !model.isActive).length,
    channels: new Set(models.map((model) => model.channel).filter(Boolean)).size
  };
}

export function filterByChannel(items, channel) {
  if (!channel || channel === "all") return items;
  return items.filter((item) => item.channel === channel);
}

export function filterBySearch(items, query, fields) {
  const normalized = readString(query).toLowerCase();
  if (!normalized) return items;
  return items.filter((item) => {
    return fields.some((field) => {
      const value = field.split(".").reduce((current, key) => {
        return isRecord(current) ? current[key] : undefined;
      }, item);
      if (value === null || value === undefined) return false;
      const searchable = typeof value === "object"
        ? JSON.stringify(value)
        : String(value);
      return searchable.toLowerCase().includes(normalized);
    });
  });
}

export function csvEscape(value) {
  if (value === null || value === undefined) return '""';
  const text = typeof value === "string" ? value : JSON.stringify(value);
  return `"${text.replaceAll('"', '""')}"`;
}

export function toCsv(rows, columns) {
  const header = columns.map((column) => csvEscape(column.label)).join(",");
  const body = rows.map((row) => {
    return columns.map((column) => {
      const value = column.value(row);
      return csvEscape(value);
    }).join(",");
  });
  return [header, ...body].join("\r\n");
}

export function safeFilename(value) {
  const cleaned = readString(value, "astroguard-export")
    .toLowerCase()
    .replace(/[^a-z0-9_-]+/g, "-")
    .replace(/^-+|-+$/g, "");
  return cleaned || "astroguard-export";
}

export function buildQuery(parameters = {}) {
  const query = new URLSearchParams();
  const channel = normalizeChannel(parameters.channel);
  if (channel) query.set("channel", channel);
  const limit = normalizeLimit(parameters.limit);
  query.set("limit", String(limit));
  const serialized = query.toString();
  return serialized ? `?${serialized}` : "";
}

export function describeApiError(error) {
  if (error instanceof Error && error.message.trim()) return error.message;
  return "The backend request could not be completed.";
}

export function isAbortError(error) {
  return error instanceof Error && error.name === "AbortError";
}

export function resolveSeverityLabel(prediction) {
  if (prediction === 1) return "Flagged";
  if (prediction === 0) return "Not flagged";
  return "Unknown";
}

export function resolveConnectionLabel(state) {
  const normalized = readString(state, "unknown").toLowerCase();
  if (["available", "operational", "ready", "ok", "healthy"].includes(normalized)) {
    return "Available";
  }
  if (["degraded", "partial", "warning"].includes(normalized)) {
    return "Degraded";
  }
  if (["offline", "unavailable", "error", "failed"].includes(normalized)) {
    return "Unavailable";
  }
  return "Unknown";
}