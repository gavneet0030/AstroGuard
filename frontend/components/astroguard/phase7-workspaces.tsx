"use client";

import type { ReactNode } from "react";

import {
  Activity,
  AlertTriangle,
  ArrowDownToLine,
  BrainCircuit,
  CheckCircle2,
  Clock3,
  Database,
  Filter,
  RefreshCw,
  Search,
  ShieldAlert,
  Signal,
  Waves
} from "lucide-react";
import { useMemo, useState } from "react";
import { useRemoteResource } from "@/hooks/use-remote-resource";
import {
  fetchInferenceEvents,
  fetchModelObservatory,
  fetchTelemetryRecords
} from "@/lib/api/phase7";
import {
  filterByChannel,
  filterBySearch,
  formatTimestamp,
  resolveConnectionLabel,
  resolveSeverityLabel,
  safeFilename,
  summarizeInferenceEvents,
  summarizeModels,
  summarizeTelemetry,
  toCsv
} from "@/lib/api/phase7-contracts.mjs";

const EMPTY_TELEMETRY_RECORDS: TelemetryRecord[] = [];
const EMPTY_INFERENCE_EVENTS: InferenceEvent[] = [];
const EMPTY_MODEL_ARTIFACTS: ModelArtifact[] = [];

import type {
  CsvColumn,
  InferenceEvent,
  ModelArtifact,
  TelemetryRecord
} from "@/lib/api/phase7-contracts.mjs";

type ChannelFilter = "all" | "a-1" | "p-1";


function SectionHeader({
  eyebrow,
  title,
  description
}: {
  eyebrow: string;
  title: string;
  description: string;
}) {
  return (
    <div className="ag-section-header">
      <div>
        <span className="ag-eyebrow">{eyebrow}</span>
        <h2>{title}</h2>
        <p>{description}</p>
      </div>
    </div>
  );
}


function Metric({
  label,
  value,
  detail,
  icon
}: {
  label: string;
  value: string;
  detail: string;
  icon: ReactNode;
}) {
  return (
    <article className="ag-workspace-card ag-live-metric">
      <div className="ag-live-metric-top">
        <span>{label}</span>
        <span className="ag-live-metric-icon">{icon}</span>
      </div>
      <strong>{value}</strong>
      <small>{detail}</small>
    </article>
  );
}

function ResourceState({
  loading,
  refreshing,
  error,
  updatedAt,
  onRefresh
}: {
  loading: boolean;
  refreshing: boolean;
  error: string | null;
  updatedAt: string | null;
  onRefresh: () => void;
}) {
  return (
    <div className="ag-live-resource-state" aria-live="polite">
      <span className={`ag-live-indicator ${error ? "is-error" : loading ? "is-loading" : "is-ready"}`} />
      <span>{error ? "Backend request failed" : loading ? "Loading verified records" : "Backend data connected"}</span>
      {updatedAt ? <time dateTime={updatedAt}>Updated {formatTimestamp(updatedAt)}</time> : null}
      {refreshing ? <span className="ag-live-subtle">Refreshingâ€¦</span> : null}
      <button className="ag-live-icon-button" type="button" onClick={onRefresh} aria-label="Refresh data" disabled={refreshing}>
        <RefreshCw size={15} />
      </button>
    </div>
  );
}

function ErrorNotice({ message }: { message: string }) {
  return (
    <div className="ag-live-error" role="alert">
      <AlertTriangle size={17} />
      <div>
        <strong>Unable to retrieve current backend data</strong>
        <p>{message}</p>
        <small>Check that the FastAPI service is running and the configured API base URL is correct.</small>
      </div>
    </div>
  );
}

function EmptyNotice({
  title,
  description
}: {
  title: string;
  description: string;
}) {
  return (
    <div className="ag-live-empty">
      <Database size={22} />
      <strong>{title}</strong>
      <p>{description}</p>
    </div>
  );
}

function SearchControl({
  value,
  onChange,
  placeholder
}: {
  value: string;
  onChange: (value: string) => void;
  placeholder: string;
}) {
  return (
    <label className="ag-live-search">
      <Search size={15} />
      <input
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder={placeholder}
        aria-label="Search records"
      />
    </label>
  );
}

function ChannelControl({
  value,
  onChange
}: {
  value: ChannelFilter;
  onChange: (value: ChannelFilter) => void;
}) {
  return (
    <label className="ag-live-filter">
      <Filter size={14} />
      <select
        value={value}
        onChange={(event) => onChange(event.target.value as ChannelFilter)}
        aria-label="Filter by telemetry channel"
      >
        <option value="all">All channels</option>
        <option value="a-1">A-1</option>
        <option value="p-1">P-1</option>
      </select>
    </label>
  );
}

function downloadCsv<T>(
  rows: T[],
  columns: CsvColumn<T>[],
  filename: string
) {
  const csv = toCsv(rows, columns);
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = `${safeFilename(filename)}.csv`;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

function TableFrame({
  headers,
  children
}: {
  headers: string[];
  children: ReactNode;
}) {
  return (
    <div className="ag-live-table-wrap">
      <table className="ag-live-table">
        <thead>
          <tr>{headers.map((header) => <th key={header}>{header}</th>)}</tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}

function StatusPill({ value }: { value: string }) {
  const normalized = value.toLowerCase();
  const tone = normalized.includes("flag") || normalized.includes("active")
    ? "warning"
    : normalized.includes("unknown") || normalized.includes("unavailable")
      ? "muted"
      : "success";
  return <span className={`ag-live-pill ${tone}`}>{value}</span>;
}

export function TelemetryWorkspace() {
  const [channel, setChannel] = useState<ChannelFilter>("all");
  const [search, setSearch] = useState("");
  const resource = useRemoteResource(
    (signal) => fetchTelemetryRecords({ channel: channel === "all" ? undefined : channel, limit: 500, signal }),
    [channel],
    15000
  );

  const records = resource.data ?? EMPTY_TELEMETRY_RECORDS;
  const summary = useMemo(() => summarizeTelemetry(records), [records]);
  const filtered = useMemo(() => {
    return filterBySearch(
      filterByChannel(records, channel),
      search,
      ["id", "source", "channel", "payload"]
    );
  }, [records, channel, search]);

  const columns: CsvColumn<TelemetryRecord>[] = [
    { label: "Record ID", value: (row) => row.id },
    { label: "Channel", value: (row) => row.channel },
    { label: "Event timestamp", value: (row) => row.eventTimestamp },
    { label: "Source", value: (row) => row.source },
    { label: "Payload", value: (row) => row.payload },
    { label: "Created at", value: (row) => row.createdAt }
  ];

  return (
    <div className="ag-workspace">
      <SectionHeader
        eyebrow="TELEMETRY / OBSERVATION"
        title="Telemetry channels"
        description="Inspect persisted telemetry records returned by the AstroGuard database API."
      />
      <ResourceState
        loading={resource.loading}
        refreshing={resource.refreshing}
        error={resource.error}
        updatedAt={resource.updatedAt}
        onRefresh={() => void resource.refresh()}
      />
      {resource.error ? <ErrorNotice message={resource.error} /> : null}
      <div className="ag-workspace-cards">
        <Metric label="Records returned" value={resource.loading && !resource.data ? "â€¦" : String(summary.total)} detail="Current API response" icon={<Activity size={18} />} />
        <Metric label="Channels represented" value={String(summary.channels)} detail="Distinct channels in response" icon={<Signal size={18} />} />
        <Metric label="Latest event" value={summary.latestTimestamp ? formatTimestamp(summary.latestTimestamp) : "â€”"} detail="From returned event timestamps" icon={<Clock3 size={18} />} />
      </div>
      <section className="ag-panel ag-workspace-panel">
        <div className="ag-panel-heading">
          <div className="ag-panel-title"><Waves size={18} /><h2>TELEMETRY RECORDS</h2></div>
          <div className="ag-live-toolbar">
            <ChannelControl value={channel} onChange={setChannel} />
            <SearchControl value={search} onChange={setSearch} placeholder="Search recordsâ€¦" />
            <button className="ag-live-action" type="button" onClick={() => downloadCsv(filtered, columns, "astroguard-telemetry") } disabled={!filtered.length}>
              <ArrowDownToLine size={14} /> Export CSV
            </button>
          </div>
        </div>
        {resource.loading && !resource.data ? <EmptyNotice title="Loading telemetry" description="Waiting for the telemetry records endpoint." /> : null}
        {!resource.loading && !resource.error && filtered.length === 0 ? <EmptyNotice title="No telemetry records returned" description="The backend returned no records matching the current filters. This is not replaced with fabricated sample data." /> : null}
        {filtered.length > 0 ? (
          <TableFrame headers={["RECORD","CHANNEL","EVENT TIME","SOURCE","PAYLOAD"]}>
            {filtered.map((record) => (
              <tr key={record.id}>
                <td className="ag-live-mono">{record.id}</td>
                <td><StatusPill value={record.channel} /></td>
                <td>{formatTimestamp(record.eventTimestamp)}</td>
                <td>{record.source}</td>
                <td><code className="ag-live-payload">{JSON.stringify(record.payload)}</code></td>
              </tr>
            ))}
          </TableFrame>
        ) : null}
        <div className="ag-data-notice"><ShieldAlert size={15} /> Values are records returned by the configured AstroGuard backend. They are not asserted to be live spacecraft telemetry.</div>
      </section>
    </div>
  );
}

export function AnomalyWorkspace() {
  const [channel, setChannel] = useState<ChannelFilter>("all");
  const [search, setSearch] = useState("");
  const [prediction, setPrediction] = useState("all");
  const resource = useRemoteResource(
    (signal) => fetchInferenceEvents({ channel: channel === "all" ? undefined : channel, limit: 500, signal }),
    [channel],
    15000
  );

  const events = resource.data ?? EMPTY_INFERENCE_EVENTS;
  const summary = useMemo(() => summarizeInferenceEvents(events), [events]);
  const filtered = useMemo(() => {
    const byChannel = filterByChannel(events, channel);
    const byPrediction = prediction === "all"
      ? byChannel
      : byChannel.filter((event) => prediction === "flagged" ? event.isFlagged : event.prediction === 0);
    return filterBySearch(byPrediction, search, ["id", "channel", "modelName", "modelVersion", "inputFingerprint"]);
  }, [events, channel, prediction, search]);

  const columns: CsvColumn<InferenceEvent>[] = [
    { label: "Event ID", value: (row) => row.id },
    { label: "Channel", value: (row) => row.channel },
    { label: "Model", value: (row) => row.modelName },
    { label: "Version", value: (row) => row.modelVersion },
    { label: "Prediction", value: (row) => row.prediction },
    { label: "Anomaly score", value: (row) => row.anomalyScore },
    { label: "Created at", value: (row) => row.createdAt }
  ];

  return (
    <div className="ag-workspace">
      <SectionHeader
        eyebrow="ANOMALY INTELLIGENCE"
        title="Inference event review"
        description="Review persisted model inference events. Prediction value 1 is shown as flagged; no unprovided severity scale is invented."
      />
      <ResourceState loading={resource.loading} refreshing={resource.refreshing} error={resource.error} updatedAt={resource.updatedAt} onRefresh={() => void resource.refresh()} />
      {resource.error ? <ErrorNotice message={resource.error} /> : null}
      <div className="ag-workspace-cards">
        <Metric label="Inference events" value={String(summary.total)} detail="Records returned by API" icon={<Activity size={18} />} />
        <Metric label="Flagged predictions" value={String(summary.flagged)} detail="prediction = 1" icon={<AlertTriangle size={18} />} />
        <Metric label="Average anomaly score" value={summary.averageScore === null ? "â€”" : summary.averageScore.toFixed(4)} detail="Arithmetic mean of returned scores" icon={<ShieldAlert size={18} />} />
      </div>
      <section className="ag-panel ag-workspace-panel">
        <div className="ag-panel-heading">
          <div className="ag-panel-title"><AlertTriangle size={18} /><h2>INFERENCE EVENT QUEUE</h2></div>
          <div className="ag-live-toolbar">
            <ChannelControl value={channel} onChange={setChannel} />
            <label className="ag-live-filter">
              <Filter size={14} />
              <select value={prediction} onChange={(event) => setPrediction(event.target.value)} aria-label="Filter prediction">
                <option value="all">All predictions</option>
                <option value="flagged">Flagged (1)</option>
                <option value="normal">Not flagged (0)</option>
              </select>
            </label>
            <SearchControl value={search} onChange={setSearch} placeholder="Search eventsâ€¦" />
            <button className="ag-live-action" type="button" onClick={() => downloadCsv(filtered, columns, "astroguard-inference-events")} disabled={!filtered.length}>
              <ArrowDownToLine size={14} /> Export CSV
            </button>
          </div>
        </div>
        {resource.loading && !resource.data ? <EmptyNotice title="Loading inference events" description="Waiting for the persisted inference event endpoint." /> : null}
        {!resource.loading && !resource.error && filtered.length === 0 ? <EmptyNotice title="No inference events returned" description="No events match the selected channel, prediction and search filters." /> : null}
        {filtered.length > 0 ? (
          <TableFrame headers={["EVENT","CHANNEL","MODEL","PREDICTION","ANOMALY SCORE","CREATED"]}>
            {filtered.map((event) => (
              <tr key={event.id}>
                <td className="ag-live-mono">{event.id}</td>
                <td>{event.channel}</td>
                <td>{event.modelName}<small className="ag-live-subline">{event.modelVersion}</small></td>
                <td><StatusPill value={resolveSeverityLabel(event.prediction)} /></td>
                <td className="ag-live-mono">{event.anomalyScore === null ? "â€”" : event.anomalyScore.toFixed(6)}</td>
                <td>{formatTimestamp(event.createdAt)}</td>
              </tr>
            ))}
          </TableFrame>
        ) : null}
        <div className="ag-data-notice"><ShieldAlert size={15} /> The backend schema provides binary prediction and anomaly_score. No critical/high/medium/low severity classification is inferred here.</div>
      </section>
    </div>
  );
}

export function ModelWorkspace() {
  const resource = useRemoteResource(
    (signal) => fetchModelObservatory(signal),
    [],
    30000
  );

  const data = resource.data;
  const registry: ModelArtifact[] = data?.registry ?? EMPTY_MODEL_ARTIFACTS;
  const summary = useMemo(() => summarizeModels(registry), [registry]);
  const columns: CsvColumn<ModelArtifact>[] = [
    { label: "ID", value: (row) => row.id },
    { label: "Channel", value: (row) => row.channel },
    { label: "Model", value: (row) => row.modelName },
    { label: "Version", value: (row) => row.version },
    { label: "Active", value: (row) => row.isActive },
    { label: "Artifact path", value: (row) => row.artifactPath },
    { label: "Checksum", value: (row) => row.checksum },
    { label: "Created at", value: (row) => row.createdAt }
  ];

  return (
    <div className="ag-workspace">
      <SectionHeader
        eyebrow="AI MODEL OBSERVATORY"
        title="Model registry"
        description="Inspect registered artifacts and ML inference service metadata returned by the backend."
      />
      <ResourceState loading={resource.loading} refreshing={resource.refreshing} error={resource.error} updatedAt={resource.updatedAt} onRefresh={() => void resource.refresh()} />
      {resource.error ? <ErrorNotice message={resource.error} /> : null}
      {data?.errors.length ? (
        <div className="ag-live-warning" role="status">
          <AlertTriangle size={16} />
          <span>One or more model endpoints did not respond. Available endpoint results are shown without substituting sample data.</span>
        </div>
      ) : null}
      <div className="ag-workspace-cards">
        <Metric label="Registered artifacts" value={String(summary.total)} detail="Database model registry" icon={<BrainCircuit size={18} />} />
        <Metric label="Active artifacts" value={String(summary.active)} detail="is_active = true" icon={<CheckCircle2 size={18} />} />
        <Metric label="ML service" value={data?.status ? resolveConnectionLabel(data.status.status) : "Unknown"} detail={data?.status?.models.length ? `${data.status.models.length} model identifiers advertised` : "No model identifiers returned"} icon={<Signal size={18} />} />
      </div>
      <section className="ag-panel ag-workspace-panel">
        <div className="ag-panel-heading">
          <div className="ag-panel-title"><BrainCircuit size={18} /><h2>REGISTERED MODEL ARTIFACTS</h2></div>
          <button className="ag-live-action" type="button" onClick={() => downloadCsv(registry, columns, "astroguard-model-registry")} disabled={!registry.length}>
            <ArrowDownToLine size={14} /> Export CSV
          </button>
        </div>
        {resource.loading && !data ? <EmptyNotice title="Loading model registry" description="Checking database registry and ML service endpoints." /> : null}
        {!resource.loading && registry.length === 0 ? <EmptyNotice title="No registered model artifacts" description="The registry endpoint returned no model artifacts. ML service availability is displayed separately." /> : null}
        {registry.length > 0 ? (
          <TableFrame headers={["MODEL","CHANNEL","VERSION","STATUS","CREATED"]}>
            {registry.map((model) => (
              <tr key={model.id}>
                <td><strong>{model.modelName}</strong><small className="ag-live-subline">{model.id}</small></td>
                <td>{model.channel}</td>
                <td className="ag-live-mono">{model.version}</td>
                <td><StatusPill value={model.isActive ? "Active" : "Inactive"} /></td>
                <td>{formatTimestamp(model.createdAt)}</td>
              </tr>
            ))}
          </TableFrame>
        ) : null}
      </section>
      <section className="ag-panel ag-workspace-panel">
        <div className="ag-panel-heading"><div className="ag-panel-title"><Database size={18} /><h2>INFERENCE SERVICE CONTRACT</h2></div></div>
        <div className="ag-live-model-status">
          <div><span>Service status</span><strong>{data?.status?.status ?? "Unknown"}</strong></div>
          <div><span>Advertised model identifiers</span><strong>{data?.status?.models.join(", ") || "None returned"}</strong></div>
          <div><span>Filesystem manifests returned</span><strong>{data?.manifests.length ?? 0}</strong></div>
        </div>
        <div className="ag-data-notice"><ShieldAlert size={15} /> Registry records, service status and filesystem manifests are separate backend contracts. Their presence does not by itself establish production deployment or model quality.</div>
      </section>
    </div>
  );
}

interface InvestigationDraft {
  id: string;
  title: string;
  note: string;
  status: "OPEN" | "REVIEWED";
  evidenceId: string;
  updatedAt: string;
}

export function InvestigationWorkspace() {
  const eventResource = useRemoteResource(
    (signal) => fetchInferenceEvents({ limit: 500, signal }),
    [],
    20000
  );
  const telemetryResource = useRemoteResource(
    (signal) => fetchTelemetryRecords({ limit: 500, signal }),
    [],
    20000
  );

  const [selectedEvent, setSelectedEvent] = useState("");
  const [note, setNote] = useState("");
  const [status, setStatus] = useState<"OPEN" | "REVIEWED">("OPEN");
  const events = eventResource.data ?? [];
  const telemetry = telemetryResource.data ?? EMPTY_TELEMETRY_RECORDS;
  const selected = events.find((event) => event.id === selectedEvent) ?? events[0] ?? null;

  const evidence = useMemo(() => {
    if (!selected) return [];
    return telemetry.filter((record) => record.channel === selected.channel).slice(0, 25);
  }, [selected, telemetry]);

  const exportCase = () => {
    if (!selected) return;
    const casePayload: InvestigationDraft = {
      id: `LOCAL-${selected.id}`,
      title: `Review of inference event ${selected.id}`,
      note,
      status,
      evidenceId: selected.id,
      updatedAt: new Date().toISOString()
    };
    const blob = new Blob([JSON.stringify({
      disclaimer: "Local export only. AstroGuard backend has no dedicated investigation persistence endpoint in the supplied source snapshot.",
      case: casePayload,
      inferenceEvent: selected,
      telemetryEvidence: evidence
    }, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `${safeFilename(casePayload.id)}.json`;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="ag-workspace">
      <SectionHeader
        eyebrow="MISSION INVESTIGATIONS"
        title="Investigation workspace"
        description="Review persisted inference events and related telemetry. Analyst notes remain in this browser session until exported."
      />
      <div className="ag-live-resource-state">
        <span className={`ag-live-indicator ${eventResource.error || telemetryResource.error ? "is-error" : "is-ready"}`} />
        <span>Inference events: {eventResource.loading ? "loading" : events.length}</span>
        <span>Telemetry records: {telemetryResource.loading ? "loading" : telemetry.length}</span>
        <button className="ag-live-icon-button" type="button" onClick={() => { void eventResource.refresh(); void telemetryResource.refresh(); }} aria-label="Refresh investigation evidence">
          <RefreshCw size={15} />
        </button>
      </div>
      {eventResource.error ? <ErrorNotice message={eventResource.error} /> : null}
      {telemetryResource.error ? <ErrorNotice message={telemetryResource.error} /> : null}
      {!eventResource.loading && events.length === 0 ? (
        <EmptyNotice title="No inference events available for review" description="The investigation workspace uses persisted inference events as review candidates. No synthetic cases are inserted." />
      ) : null}
      {selected ? (
        <div className="ag-investigation-layout">
          <section className="ag-panel ag-case-list">
            <div className="ag-panel-heading"><h2>INFERENCE EVIDENCE</h2><span className="ag-demo-tag">BACKEND RECORDS</span></div>
            {events.map((event) => (
              <button
                key={event.id}
                type="button"
                className={`ag-case-item ${selected.id === event.id ? "active" : ""}`}
                onClick={() => setSelectedEvent(event.id)}
              >
                <span>{event.channel} / {event.modelName}</span>
                <strong>{event.id}</strong>
                <small>{resolveSeverityLabel(event.prediction)} Â· {formatTimestamp(event.createdAt)}</small>
              </button>
            ))}
          </section>
          <section className="ag-panel ag-case-detail">
            <span className="ag-eyebrow">EVIDENCE REVIEW / {selected.id}</span>
            <h2>{selected.modelName}</h2>
            <p>Inference event {selected.id} was persisted for channel {selected.channel}.</p>
            <div className="ag-case-metadata">
              <div><span>PREDICTION</span><strong>{resolveSeverityLabel(selected.prediction)}</strong></div>
              <div><span>ANOMALY SCORE</span><strong>{selected.anomalyScore ?? "Not provided"}</strong></div>
              <div><span>TELEMETRY MATCHES</span><strong>{evidence.length}</strong></div>
            </div>
            <label className="ag-live-note-label">
              Analyst note (session only)
              <textarea value={note} onChange={(event) => setNote(event.target.value)} maxLength={4000} rows={5} placeholder="Record review observations. This note is not sent to the backend." />
            </label>
            <label className="ag-live-note-label">
              Review status
              <select value={status} onChange={(event) => setStatus(event.target.value as "OPEN" | "REVIEWED")}>
                <option value="OPEN">Open</option>
                <option value="REVIEWED">Reviewed</option>
              </select>
            </label>
            <button className="ag-primary-button" type="button" onClick={exportCase}>
              EXPORT REVIEW CASE <ArrowDownToLine size={16} />
            </button>
            <div className="ag-data-notice"><ShieldAlert size={15} /> Export creates a local JSON evidence bundle. It does not create a server-side investigation or change backend records.</div>
          </section>
        </div>
      ) : null}
    </div>
  );
}