export interface TelemetryRecord {
  id: string;
  channel: string;
  eventTimestamp: string | null;
  source: string;
  payload: Record<string, unknown>;
  createdAt: string | null;
}

export interface InferenceEvent {
  id: string;
  channel: string;
  modelName: string;
  modelVersion: string;
  prediction: number | null;
  anomalyScore: number | null;
  inputFingerprint: string;
  createdAt: string | null;
  isFlagged: boolean;
}

export interface ModelArtifact {
  id: string;
  channel: string;
  modelName: string;
  version: string;
  artifactPath: string;
  checksum: string;
  metadata: Record<string, unknown>;
  isActive: boolean;
  createdAt: string | null;
}

export interface MlStatus {
  status: string;
  models: string[];
}

export interface MlManifest {
  channel: string;
  modelName: string;
  version: string;
  artifactPath: string;
  checksum: string;
  metadata: Record<string, unknown>;
}

export interface CsvColumn<T> {
  label: string;
  value: (row: T) => unknown;
}

export declare function isRecord(value: unknown): value is Record<string, unknown>;
export declare function asRecord(value: unknown): Record<string, unknown>;
export declare function readString(value: unknown, fallback?: string): string;
export declare function readFiniteNumber(value: unknown, fallback?: number | null): number | null;
export declare function normalizeChannel(value: unknown): "a-1" | "p-1" | null;
export declare function normalizeLimit(value: unknown, fallback?: number): number;
export declare function normalizeTimestamp(value: unknown): string | null;
export declare function formatTimestamp(value: unknown): string;
export declare function normalizeTelemetryRecord(value: unknown): TelemetryRecord;
export declare function normalizeInferenceEvent(value: unknown): InferenceEvent;
export declare function normalizeModelArtifact(value: unknown): ModelArtifact;
export declare function normalizeMlStatus(value: unknown): MlStatus;
export declare function normalizeMlManifest(value: unknown): MlManifest;
export declare function normalizeArray(payload: unknown): unknown[];
export declare function summarizeTelemetry(records: TelemetryRecord[]): { total: number; channels: number; latestTimestamp: string | null };
export declare function summarizeInferenceEvents(events: InferenceEvent[]): { total: number; flagged: number; unflagged: number; predictionCoverage: number; averageScore: number | null };
export declare function summarizeModels(models: ModelArtifact[]): { total: number; active: number; inactive: number; channels: number };
export declare function filterByChannel<T extends {channel: string}>(items: T[], channel: string): T[];
export declare function filterBySearch<T>(items: T[], query: string, fields: string[]): T[];
export declare function csvEscape(value: unknown): string;
export declare function toCsv<T>(rows: T[], columns: CsvColumn<T>[]): string;
export declare function safeFilename(value: string): string;
export declare function buildQuery(parameters?: {channel?: string; limit?: number}): string;
export declare function describeApiError(error: unknown): string;
export declare function isAbortError(error: unknown): boolean;
export declare function resolveSeverityLabel(prediction: number | null): string;
export declare function resolveConnectionLabel(state: unknown): string;