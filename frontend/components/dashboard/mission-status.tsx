import { useSystemHealth } from "@/hooks/use-system-health";

export default function MissionStatus() {
  const { snapshot, loading, lastError, refresh } = useSystemHealth();
  const overall = snapshot?.overall;

  const stateLabel =
    loading && !snapshot
      ? "CHECKING"
      : overall === "operational"
        ? "CONNECTED"
        : overall === "degraded"
          ? "DEGRADED"
          : "NOT CONNECTED";

  const stateClass =
    overall === "operational"
      ? "ag-status-online"
      : overall === "degraded"
        ? "ag-status-warning"
        : "ag-status-offline";

  return (
    <section className="ag-dashboard-widget" aria-labelledby="mission-status-title">
      <div className="ag-dashboard-widget-heading">
        <span>SYSTEM CONNECTIVITY</span>
        <h2 id="mission-status-title">Mission status</h2>
      </div>

      <div className="ag-status-row">
        <span className={`ag-status-indicator ${stateClass}`} aria-hidden="true" />
        <strong>{stateLabel}</strong>
      </div>

      <p>
        {snapshot
          ? "Backend health is based only on verified application endpoints."
          : "No verified live spacecraft telemetry provider is currently connected."}
      </p>

      <div className="ag-status-verification">
        <span>PROVIDER STATUS</span>
        <strong>{lastError ? "CHECK FAILED" : "LIVE CHECK"}</strong>
      </div>
      <button type="button" className="ag-status-refresh" onClick={() => void refresh()}>
        Refresh status
      </button>
    </section>
  );
}