import test from "node:test";
import assert from "node:assert/strict";
import {
  CHANNELS,
  isRecord,
  asRecord,
  readString,
  readFiniteNumber,
  readBoolean,
  normalizeChannel,
  normalizeLimit,
  normalizeTimestamp,
  normalizeTelemetryRecord,
  normalizeInferenceEvent,
  normalizeModelArtifact,
  normalizeMlStatus,
  normalizeMlManifest,
  normalizeArray,
  summarizeTelemetry,
  summarizeInferenceEvents,
  summarizeModels,
  filterByChannel,
  filterBySearch,
  csvEscape,
  toCsv,
  safeFilename,
  buildQuery,
  describeApiError,
  isAbortError,
  resolveSeverityLabel,
  resolveConnectionLabel
} from "../lib/api/phase7-contracts.mjs";

test("channel allow-list is immutable and exact", () => {
  assert.deepEqual(CHANNELS, ["a-1", "p-1"]);
  assert.equal(normalizeChannel("a-1"), "a-1");
  assert.equal(normalizeChannel("p-1"), "p-1");
  assert.equal(normalizeChannel("A-1"), null);
  assert.equal(normalizeChannel(""), null);
  assert.equal(normalizeChannel(null), null);
});

test("record guard rejects arrays and primitives", () => {
  assert.equal(isRecord({}), true);
  assert.equal(isRecord([]), false);
  assert.equal(isRecord(null), false);
  assert.equal(isRecord("text"), false);
  assert.equal(isRecord(10), false);
});

test("asRecord safely returns an empty object for invalid input", () => {
  assert.deepEqual(asRecord(null), {});
  assert.deepEqual(asRecord([]), {});
  assert.deepEqual(asRecord({ value: 1 }), { value: 1 });
});

test("readString trims strings and rejects non-strings", () => {
  assert.equal(readString("  value  "), "value");
  assert.equal(readString("   ", "fallback"), "fallback");
  assert.equal(readString(123, "fallback"), "fallback");
  assert.equal(readString(null, "fallback"), "fallback");
});

test("readFiniteNumber accepts finite numbers and numeric strings", () => {
  assert.equal(readFiniteNumber(12), 12);
  assert.equal(readFiniteNumber("12.5"), 12.5);
  assert.equal(readFiniteNumber("Infinity"), null);
  assert.equal(readFiniteNumber(Number.NaN), null);
  assert.equal(readFiniteNumber("invalid"), null);
  assert.equal(readFiniteNumber(null, 7), 7);
});

test("readBoolean preserves only actual boolean values", () => {
  assert.equal(readBoolean(true), true);
  assert.equal(readBoolean(false), false);
  assert.equal(readBoolean("true", true), true);
  assert.equal(readBoolean(1, false), false);
});

test("normalizeLimit clamps and floors values", () => {
  assert.equal(normalizeLimit(1), 1);
  assert.equal(normalizeLimit(10.9), 10);
  assert.equal(normalizeLimit(500), 500);
  assert.equal(normalizeLimit(501), 500);
  assert.equal(normalizeLimit(0), 1);
  assert.equal(normalizeLimit(-20), 1);
  assert.equal(normalizeLimit("bad", 77), 77);
});

test("normalizeTimestamp accepts ISO timestamps and rejects invalid dates", () => {
  assert.equal(normalizeTimestamp("2026-11-16T00:00:00.000Z"), "2026-11-16T00:00:00.000Z");
  assert.equal(normalizeTimestamp("not-a-date"), null);
  assert.equal(normalizeTimestamp(""), null);
  assert.equal(normalizeTimestamp(null), null);
});

test("telemetry record normalization maps the backend schema", () => {
  const record = normalizeTelemetryRecord({
    id: "r-1",
    channel: "a-1",
    event_timestamp: "2026-11-16T00:00:00Z",
    source: "api",
    payload: { temperature: 21 },
    created_at: "2026-11-16T00:00:01Z"
  });
  assert.equal(record.id, "r-1");
  assert.equal(record.channel, "a-1");
  assert.equal(record.source, "api");
  assert.equal(record.payload.temperature, 21);
  assert.ok(record.eventTimestamp);
  assert.ok(record.createdAt);
});

test("telemetry normalization is defensive for malformed payloads", () => {
  const record = normalizeTelemetryRecord({
    id: null,
    channel: 1,
    event_timestamp: "bad",
    source: "",
    payload: [],
    created_at: null
  });
  assert.equal(record.id, "unknown");
  assert.equal(record.channel, "unknown");
  assert.equal(record.source, "unspecified");
  assert.deepEqual(record.payload, {});
  assert.equal(record.eventTimestamp, null);
  assert.equal(record.createdAt, null);
});

test("inference event normalization preserves binary prediction semantics", () => {
  const flagged = normalizeInferenceEvent({
    id: "e-1",
    channel: "p-1",
    model_name: "isolation_forest",
    model_version: "v1",
    prediction: 1,
    anomaly_score: 0.91,
    input_fingerprint: "fp",
    created_at: "2026-11-16T00:00:00Z"
  });
  assert.equal(flagged.isFlagged, true);
  assert.equal(flagged.prediction, 1);
  assert.equal(flagged.anomalyScore, 0.91);
  assert.equal(flagged.modelName, "isolation_forest");
});

test("inference event normalization does not invent a prediction", () => {
  const event = normalizeInferenceEvent({ prediction: "unknown", anomaly_score: "NaN" });
  assert.equal(event.prediction, null);
  assert.equal(event.anomalyScore, null);
  assert.equal(event.isFlagged, false);
});

test("model artifact normalization maps registry schema", () => {
  const model = normalizeModelArtifact({
    id: "m-1",
    channel: "a-1",
    model_name: "random_forest",
    version: "v1",
    artifact_path: "artifacts/model",
    checksum_sha256: "a".repeat(64),
    metadata_json: { framework: "sklearn" },
    is_active: true,
    created_at: "2026-11-16T00:00:00Z"
  });
  assert.equal(model.modelName, "random_forest");
  assert.equal(model.isActive, true);
  assert.equal(model.metadata.framework, "sklearn");
  assert.equal(model.checksum.length, 64);
});

test("model artifact normalization defaults missing fields safely", () => {
  const model = normalizeModelArtifact(null);
  assert.equal(model.id, "unknown");
  assert.equal(model.modelName, "unknown");
  assert.equal(model.isActive, false);
  assert.deepEqual(model.metadata, {});
});

test("ML status normalization handles absent model lists", () => {
  assert.deepEqual(normalizeMlStatus({ status: "available", models: ["one"] }), {
    status: "available",
    models: ["one"]
  });
  assert.deepEqual(normalizeMlStatus({ status: 2, models: [1, null] }), {
    status: "unknown",
    models: []
  });
});

test("ML manifest normalization accepts the documented manifest alternatives", () => {
  const manifest = normalizeMlManifest({
    channel: "a-1",
    name: "forest",
    version: "v2",
    metadata: { owner: "research" }
  });
  assert.equal(manifest.modelName, "forest");
  assert.equal(manifest.version, "v2");
  assert.equal(manifest.metadata.owner, "research");
});

test("normalizeArray accepts list and items envelope", () => {
  assert.deepEqual(normalizeArray([1, 2]), [1, 2]);
  assert.deepEqual(normalizeArray({ items: [3] }), [3]);
  assert.deepEqual(normalizeArray({ items: "bad" }), []);
  assert.deepEqual(normalizeArray(null), []);
});

test("telemetry summary counts records and channels", () => {
  const records = [
    normalizeTelemetryRecord({ channel: "a-1", event_timestamp: "2026-01-01T00:00:00Z" }),
    normalizeTelemetryRecord({ channel: "p-1", event_timestamp: "2026-01-02T00:00:00Z" }),
    normalizeTelemetryRecord({ channel: "a-1", event_timestamp: "2026-01-01T12:00:00Z" })
  ];
  const summary = summarizeTelemetry(records);
  assert.equal(summary.total, 3);
  assert.equal(summary.channels, 2);
  assert.equal(summary.latestTimestamp, "2026-01-02T00:00:00.000Z");
});

test("inference summary counts flagged and computes mean score", () => {
  const events = [
    normalizeInferenceEvent({ prediction: 1, anomaly_score: 0.8 }),
    normalizeInferenceEvent({ prediction: 0, anomaly_score: 0.2 }),
    normalizeInferenceEvent({ prediction: 1, anomaly_score: 0.6 })
  ];
  const summary = summarizeInferenceEvents(events);
  assert.equal(summary.total, 3);
  assert.equal(summary.flagged, 2);
  assert.equal(summary.unflagged, 1);
  assert.ok(Math.abs(summary.averageScore - 0.5333333333) < 0.000001);
});

test("inference summary handles empty events", () => {
  const summary = summarizeInferenceEvents([]);
  assert.equal(summary.total, 0);
  assert.equal(summary.flagged, 0);
  assert.equal(summary.averageScore, null);
  assert.equal(summary.predictionCoverage, 0);
});

test("model summary counts active and inactive records", () => {
  const models = [
    normalizeModelArtifact({ channel: "a-1", is_active: true }),
    normalizeModelArtifact({ channel: "p-1", is_active: false }),
    normalizeModelArtifact({ channel: "a-1", is_active: true })
  ];
  const summary = summarizeModels(models);
  assert.equal(summary.total, 3);
  assert.equal(summary.active, 2);
  assert.equal(summary.inactive, 1);
  assert.equal(summary.channels, 2);
});

test("channel filtering preserves all when filter is all", () => {
  const rows = [{ channel: "a-1" }, { channel: "p-1" }];
  assert.equal(filterByChannel(rows, "all").length, 2);
  assert.equal(filterByChannel(rows, "a-1").length, 1);
  assert.equal(filterByChannel(rows, "p-1")[0].channel, "p-1");
});

test("search filtering is case insensitive", () => {
  const rows = [{ name: "Isolation Forest" }, { name: "Random Forest" }];
  assert.equal(filterBySearch(rows, "isolation", ["name"]).length, 1);
  assert.equal(filterBySearch(rows, "FOREST", ["name"]).length, 2);
  assert.equal(filterBySearch(rows, "", ["name"]).length, 2);
});

test("search filtering supports nested payload fields", () => {
  const rows = [{ payload: { subsystem: "power" } }, { payload: { subsystem: "thermal" } }];
  assert.equal(filterBySearch(rows, "power", ["payload.subsystem"]).length, 1);
});

test("CSV escaping doubles quotes and wraps values", () => {
  assert.equal(csvEscape('a"b'), '"a""b"');
  assert.equal(csvEscape("plain"), '"plain"');
  assert.equal(csvEscape(null), '""');
  assert.equal(csvEscape({ a: 1 }), '"{""a"":1}"');
});

test("CSV generation includes headers and rows", () => {
  const csv = toCsv([{ id: "one", score: 2 }], [
    { label: "ID", value: (row) => row.id },
    { label: "Score", value: (row) => row.score }
  ]);
  assert.equal(csv, '"ID","Score"\r\n"one","2"');
});

test("safe filename strips unsafe characters", () => {
  assert.equal(safeFilename("AstroGuard / Export"), "astroguard-export");
  assert.equal(safeFilename(""), "astroguard-export");
  assert.equal(safeFilename("../../secrets"), "secrets");
});

test("buildQuery uses only supported channel values", () => {
  assert.equal(buildQuery({ channel: "a-1", limit: 50 }), "?channel=a-1&limit=50");
  assert.equal(buildQuery({ channel: "invalid", limit: 500 }), "?limit=500");
});

test("error description is stable for unknown values", () => {
  assert.equal(describeApiError(new Error("offline")), "offline");
  assert.equal(describeApiError("offline"), "The backend request could not be completed.");
});

test("abort error detection requires AbortError name", () => {
  const abort = new Error("cancelled");
  abort.name = "AbortError";
  assert.equal(isAbortError(abort), true);
  assert.equal(isAbortError(new Error("ordinary")), false);
});

test("binary prediction labels do not imply severity", () => {
  assert.equal(resolveSeverityLabel(1), "Flagged");
  assert.equal(resolveSeverityLabel(0), "Not flagged");
  assert.equal(resolveSeverityLabel(null), "Unknown");
});

test("connection labels normalize common service states", () => {
  assert.equal(resolveConnectionLabel("available"), "Available");
  assert.equal(resolveConnectionLabel("degraded"), "Degraded");
  assert.equal(resolveConnectionLabel("offline"), "Unavailable");
  assert.equal(resolveConnectionLabel("unknown"), "Unknown");
});

const malformedRecords = [
  null,
  undefined,
  [],
  "text",
  0,
  false,
  {},
  { payload: null },
  { payload: [] },
  { payload: "text" },
  { event_timestamp: "invalid" },
  { created_at: "invalid" },
  { id: 1 },
  { channel: "A-1" },
  { source: 99 },
  { payload: { nested: { values: [1, 2, 3] } } },
  { prediction: -1 },
  { prediction: 2 },
  { prediction: "1" },
  { anomaly_score: -0.1 },
  { anomaly_score: "Infinity" },
  { is_active: "yes" }
];

for (const [index, value] of malformedRecords.entries()) {
  test(`defensive normalization case ${index + 1}`, () => {
    assert.doesNotThrow(() => normalizeTelemetryRecord(value));
    assert.doesNotThrow(() => normalizeInferenceEvent(value));
    assert.doesNotThrow(() => normalizeModelArtifact(value));
    assert.doesNotThrow(() => normalizeMlStatus(value));
    assert.doesNotThrow(() => normalizeMlManifest(value));
  });
}

const limitCases = [
  [undefined, 100],
  [null, 100],
  ["", 100],
  ["abc", 100],
  [1, 1],
  [2, 2],
  [10, 10],
  [20.7, 20],
  [99.9, 99],
  [100, 100],
  [101, 101],
  [250, 250],
  [499, 499],
  [500, 500],
  [501, 500],
  [1000, 500],
  [-1, 1],
  [-100, 1],
  [0, 1],
  [0.9, 1],
  [1.9, 1],
  ["25", 25],
  ["500", 500],
  ["501", 500],
  ["-5", 1],
  [Number.NaN, 100],
  [Number.POSITIVE_INFINITY, 100],
  [Number.NEGATIVE_INFINITY, 100]
];

for (const [input, expected] of limitCases) {
  test(`limit normalization ${String(input)} -> ${expected}`, () => {
    assert.equal(normalizeLimit(input), expected);
  });
}

const channelCases = [
  ["a-1", "a-1"],
  ["p-1", "p-1"],
  ["A-1", null],
  ["P-1", null],
  [" a-1 ", null],
  ["a1", null],
  ["p1", null],
  ["", null],
  [null, null],
  [undefined, null],
  [1, null],
  [false, null],
  [[], null],
  [{}, null]
];

for (const [input, expected] of channelCases) {
  test(`channel validation ${String(input)}`, () => {
    assert.equal(normalizeChannel(input), expected);
  });
}

const timestampCases = [
  ["2026-01-01T00:00:00Z", true],
  ["2026-11-16T12:30:00+05:30", true],
  ["2024-02-29T12:00:00Z", true],
  ["2025-02-29T12:00:00Z", false],
  ["not-a-date", false],
  ["", false],
  [null, false],
  [undefined, false],
  [123, false],
  [[], false],
  [{}, false]
];

for (const [input, valid] of timestampCases) {
  test(`timestamp validity ${String(input)}`, () => {
    const result = normalizeTimestamp(input);
    assert.equal(result !== null, valid);
  });
}

const filenameCases = [
  ["hello world", "hello-world"],
  ["UPPER CASE", "upper-case"],
  ["a/b/c", "a-b-c"],
  ["..", "astroguard-export"],
  ["---", "astroguard-export"],
  ["a___b", "a___b"],
  ["report.csv", "report-csv"],
  ["space systems", "space-systems"],
  ["telemetry:records", "telemetry-records"],
  ["  trim  ", "trim"]
];

for (const [input, expected] of filenameCases) {
  test(`filename safety ${input}`, () => {
    assert.equal(safeFilename(input), expected);
  });
}

const severityCases = [
  [1, "Flagged"],
  [0, "Not flagged"],
  [null, "Unknown"],
  [undefined, "Unknown"],
  [-1, "Unknown"],
  [2, "Unknown"],
  ["1", "Unknown"]
];

for (const [input, expected] of severityCases) {
  test(`prediction label ${String(input)}`, () => {
    assert.equal(resolveSeverityLabel(input), expected);
  });
}

const connectionCases = [
  ["available", "Available"],
  ["operational", "Available"],
  ["ready", "Available"],
  ["ok", "Available"],
  ["healthy", "Available"],
  ["degraded", "Degraded"],
  ["partial", "Degraded"],
  ["warning", "Degraded"],
  ["offline", "Unavailable"],
  ["unavailable", "Unavailable"],
  ["error", "Unavailable"],
  ["failed", "Unavailable"],
  ["pending", "Unknown"],
  ["", "Unknown"],
  [null, "Unknown"]
];

for (const [input, expected] of connectionCases) {
  test(`service state label ${String(input)}`, () => {
    assert.equal(resolveConnectionLabel(input), expected);
  });
}