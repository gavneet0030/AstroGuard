"use client";

import {
  useCallback,
  useEffect,
  useMemo,
  useState,
} from "react";

import styles from "./space-weather-dashboard.module.css";

import {
  asWeatherSummary,
  finiteNumber,
  safeText,
  type WeatherProduct,
  type WeatherRecord,
  type WeatherSummary,
} from "../../lib/space/weather-contracts";

const DEFAULT_API_BASE =
  "http://127.0.0.1:8000/api/v1/space";

function getApiBase(): string {
  const configured =
    process.env.NEXT_PUBLIC_ASTROGUARD_SPACE_API_BASE_URL;

  return (configured || DEFAULT_API_BASE).replace(/\/+$/, "");
}

function formatNumber(
  value: unknown,
  digits = 2,
  suffix = "",
): string {
  const number = finiteNumber(value);
  if (number === null) return "—";
  return `${number.toFixed(digits)}${suffix}`;
}

function formatTimestamp(value: unknown): string {
  if (typeof value !== "string" || !value.trim()) {
    return "Timestamp unavailable";
  }

  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;

  return parsed.toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "medium",
  });
}

function getRecordValue(
  record: WeatherRecord | undefined,
  key: string,
): unknown {
  if (!record) return null;
  return record[key];
}

function getProductRecords(
  product: WeatherProduct | undefined,
): WeatherRecord[] {
  if (!product || !Array.isArray(product.records)) return [];
  return product.records.filter(
    (item): item is WeatherRecord =>
      typeof item === "object" &&
      item !== null &&
      !Array.isArray(item),
  );
}

function getKpTone(value: unknown): string {
  const kp = finiteNumber(value);
  if (kp === null) return styles.neutral;

  if (kp >= 7) return styles.severe;
  if (kp >= 5) return styles.elevated;
  if (kp >= 4) return styles.moderate;

  return styles.normal;
}

function MetricCard({
  label,
  value,
  unit,
  detail,
  tone,
}: {
  label: string;
  value: string;
  unit?: string;
  detail: string;
  tone?: string;
}) {
  return (
    <article className={`${styles.metricCard} ${tone || ""}`}>
      <div className={styles.metricLabel}>{label}</div>
      <div className={styles.metricValue}>
        {value}
        {unit ? <span className={styles.metricUnit}>{unit}</span> : null}
      </div>
      <div className={styles.metricDetail}>{detail}</div>
    </article>
  );
}

function SectionHeader({
  eyebrow,
  title,
  description,
}: {
  eyebrow: string;
  title: string;
  description: string;
}) {
  return (
    <div className={styles.sectionHeader}>
      <div>
        <div className={styles.eyebrow}>{eyebrow}</div>
        <h2>{title}</h2>
        <p>{description}</p>
      </div>
    </div>
  );
}

function KpHistory({
  product,
}: {
  product: WeatherProduct | undefined;
}) {
  const records = useMemo(
    () => getProductRecords(product).slice(-12).reverse(),
    [product],
  );

  if (records.length === 0) {
    return (
      <div className={styles.emptyState}>
        No Kp observations are currently available.
      </div>
    );
  }

  return (
    <div className={styles.tableWrap}>
      <table className={styles.dataTable}>
        <thead>
          <tr>
            <th>Observation time</th>
            <th>Kp index</th>
            <th>Running value</th>
          </tr>
        </thead>
        <tbody>
          {records.map((record, index) => {
            const key = `${safeText(record.time_tag, "unknown")}-${index}`;
            const kp = getRecordValue(record, "Kp");

            return (
              <tr key={key}>
                <td>{formatTimestamp(record.time_tag)}</td>
                <td>
                  <span className={styles.kpPill}>
                    {formatNumber(kp, 2)}
                  </span>
                </td>
                <td>{safeText(record.a_running, "—")}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function AlertList({
  product,
}: {
  product: WeatherProduct | undefined;
}) {
  const records = useMemo(() => {
    return getProductRecords(product)
      .sort((left, right) => {
        const leftTime = Date.parse(safeText(left.issue_datetime, ""));
        const rightTime = Date.parse(safeText(right.issue_datetime, ""));

        if (!Number.isFinite(leftTime)) {
          return Number.isFinite(rightTime) ? 1 : 0;
        }
        if (!Number.isFinite(rightTime)) return -1;
        return rightTime - leftTime;
      })
      .slice(0, 8);
  }, [product]);

  if (records.length === 0) {
    return (
      <div className={styles.emptyState}>
        No alert records were returned by the latest NOAA feed response.
      </div>
    );
  }

  return (
    <div className={styles.alertList}>
      {records.map((record, index) => (
        <article
          className={styles.alertItem}
          key={`${safeText(record.serial_number, "alert")}-${index}`}
        >
          <div className={styles.alertTopline}>
            <span className={styles.alertType}>
              {safeText(record.message_type, "NOAA message")}
            </span>
            <span className={styles.alertTime}>
              {formatTimestamp(record.issue_datetime)}
            </span>
          </div>
          <p>{safeText(record.message, "No message text supplied.")}</p>
          <div className={styles.alertMeta}>
            Product: {safeText(record.product_id, "Not specified")}
            {" · "}
            Serial: {safeText(record.serial_number, "—")}
          </div>
        </article>
      ))}
    </div>
  );
}

function SolarWindPanel({
  summary,
}: {
  summary: WeatherSummary;
}) {
  const plasma = summary.observations?.solar_wind;
  const magnetic = summary.observations?.magnetic_field;

  return (
    <div className={styles.solarGrid}>
      <MetricCard
        label="Solar-wind speed"
        value={formatNumber(plasma?.speed_km_s, 0)}
        unit="km/s"
        detail={`Observed: ${formatTimestamp(plasma?.time_tag)}`}
      />
      <MetricCard
        label="Proton density"
        value={formatNumber(plasma?.density_cm3, 2)}
        unit="cm⁻³"
        detail="Solar-wind plasma feed"
      />
      <MetricCard
        label="Temperature"
        value={formatNumber(plasma?.temperature_k, 0)}
        unit="K"
        detail="Solar-wind plasma feed"
      />
      <MetricCard
        label="Total magnetic field"
        value={formatNumber(magnetic?.bt_nt, 2)}
        unit="nT"
        detail={`Observed: ${formatTimestamp(magnetic?.time_tag)}`}
      />
      <MetricCard
        label="Bz GSM"
        value={formatNumber(magnetic?.bz_gsm_nt, 2)}
        unit="nT"
        detail="GSM magnetic-field component"
      />
    </div>
  );
}

export default function SpaceWeatherDashboard() {
  const [data, setData] = useState<WeatherSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastUpdated, setLastUpdated] = useState<string | null>(null);

  const loadDashboard = useCallback(async (manual = false) => {
    if (manual) {
      setRefreshing(true);
    } else {
      setLoading(true);
    }

    setError(null);

    try {
      const response = await fetch(
        `${getApiBase()}/weather/summary`,
        {
          method: "GET",
          headers: { Accept: "application/json" },
          cache: "no-store",
        },
      );

      if (!response.ok) {
        const body = await response.text();
        throw new Error(
          `Space-weather API returned HTTP ${response.status}: ${body.slice(0, 180)}`,
        );
      }

      const payload: unknown = await response.json();
      const parsed = asWeatherSummary(payload);

      if (!parsed) {
        throw new Error("The API returned an invalid weather summary.");
      }

      setData(parsed);
      setLastUpdated(new Date().toISOString());

      if (
        parsed.status === "partial" &&
        Object.keys(parsed.errors || {}).length > 0
      ) {
        setError(
          "Some NOAA feeds are unavailable. Available observations are still displayed.",
        );
      }
    } catch (caught) {
      const message =
        caught instanceof Error
          ? caught.message
          : "Unknown dashboard request error";

      setError(message);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    void loadDashboard();
  }, [loadDashboard]);

  const observations = data?.observations;
  const kpValue = observations?.kp?.value;
  const alertCount = observations?.recent_alert_count ?? 0;
  const kpTone = getKpTone(kpValue);

  const feedErrors = Object.entries(data?.errors || {});

  return (
    <main className={styles.page}>
      <div className={styles.pageShell}>
        <header className={styles.hero}>
          <div className={styles.heroCopy}>
            <div className={styles.eyebrow}>
              ASTROGUARD / SPACE INTELLIGENCE
            </div>
            <h1>Space Weather</h1>
            <p>
              Monitor geomagnetic activity, solar-wind observations,
              interplanetary magnetic-field measurements and NOAA alerts.
            </p>
            <div className={styles.sourceLine}>
              <span className={styles.liveDot} />
              NOAA Space Weather Prediction Center
            </div>
          </div>

          <div className={styles.heroActions}>
            <div className={styles.updateInfo}>
              <span>Dashboard refreshed</span>
              <strong>{formatTimestamp(lastUpdated)}</strong>
            </div>
            <button
              type="button"
              className={styles.refreshButton}
              onClick={() => void loadDashboard(true)}
              disabled={loading || refreshing}
            >
              {refreshing ? "Refreshing…" : "Refresh data"}
            </button>
          </div>
        </header>

        {error ? (
          <div
            className={styles.notice}
            role="status"
            aria-live="polite"
          >
            <strong>Data status</strong>
            <span>{error}</span>
          </div>
        ) : null}

        {loading && !data ? (
          <div className={styles.loadingPanel}>
            <div className={styles.loadingSpinner} />
            <strong>Loading NOAA observations</strong>
            <span>Contacting the AstroGuard space-weather API.</span>
          </div>
        ) : null}

        {!loading && !data && error ? (
          <div className={styles.errorPanel}>
            <h2>Weather data unavailable</h2>
            <p>
              Confirm that the AstroGuard backend is running and that
              the space-weather API base URL is configured correctly.
            </p>
            <button
              type="button"
              className={styles.refreshButton}
              onClick={() => void loadDashboard(true)}
            >
              Retry request
            </button>
          </div>
        ) : null}

        {data ? (
          <>
            <section className={styles.overviewSection}>
              <SectionHeader
                eyebrow="01 / GEOMAGNETIC CONDITIONS"
                title="Planetary activity"
                description="Latest planetary Kp observation supplied by NOAA."
              />

              <div className={styles.overviewGrid}>
                <article className={`${styles.kpCard} ${kpTone}`}>
                  <div className={styles.metricLabel}>
                    PLANETARY K-INDEX
                  </div>
                  <div className={styles.kpValue}>
                    {formatNumber(kpValue, 2)}
                  </div>
                  <div className={styles.kpScale}>
                    <span>0 · Quiet</span>
                    <span>5 · Storm threshold</span>
                    <span>9 · Extreme</span>
                  </div>
                  <div className={styles.kpTime}>
                    {formatTimestamp(observations?.kp?.time_tag)}
                  </div>
                </article>

                <div className={styles.overviewMetrics}>
                  <MetricCard
                    label="Solar-wind velocity"
                    value={formatNumber(
                      observations?.solar_wind?.speed_km_s,
                      0,
                    )}
                    unit="km/s"
                    detail="Latest plasma observation"
                  />
                  <MetricCard
                    label="Returned NOAA alert records"
                    value={String(alertCount)}
                    detail="Records in the returned NOAA alert feed"
                  />
                </div>
              </div>
            </section>

            <section className={styles.section}>
              <SectionHeader
                eyebrow="02 / SOLAR-WIND ENVIRONMENT"
                title="Solar-wind telemetry"
                description="Plasma and interplanetary magnetic-field measurements."
              />
              <SolarWindPanel summary={data} />
            </section>

            <section className={styles.section}>
              <SectionHeader
                eyebrow="03 / HISTORICAL OBSERVATIONS"
                title="Kp observation history"
                description="Most recent records returned by the NOAA Kp product."
              />
              <KpHistory product={data.products?.kp} />
            </section>

            <section className={styles.section}>
              <SectionHeader
                eyebrow="04 / SPACE-WEATHER BULLETINS"
                title="NOAA alerts"
                description="Returned messages are ordered by issue time. Check timestamps before treating one as current."
              />
              <AlertList product={data.products?.alerts} />
            </section>

            {feedErrors.length > 0 ? (
              <section className={styles.section}>
                <SectionHeader
                  eyebrow="05 / PROVIDER HEALTH"
                  title="Unavailable feeds"
                  description="These products could not be retrieved during the latest summary request."
                />
                <div className={styles.errorList}>
                  {feedErrors.map(([product, message]) => (
                    <div className={styles.errorRow} key={product}>
                      <strong>{product}</strong>
                      <span>{message}</span>
                    </div>
                  ))}
                </div>
              </section>
            ) : null}

            <footer className={styles.disclaimer}>
              <strong>Interpretation boundary</strong>
              <p>
                These panels display upstream observations and provider
                messages. Kp, solar-wind speed and magnetic-field values
                are not, by themselves, satellite collision probabilities,
                spacecraft failure predictions, radiation-dose estimates
                or operational commands.
              </p>
              <span>
                {safeText(
                  data.interpretation_note,
                  "Observational data only.",
                )}
              </span>
              <span>
                Source: {safeText(data.source, "NOAA SWPC")}
              </span>
            </footer>
          </>
        ) : null}
      </div>
    </main>
  );
}