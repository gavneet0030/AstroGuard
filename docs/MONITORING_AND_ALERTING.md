# Monitoring and Alerting

## Current observability

- `/health` reports application-process liveness.
- `/ready` checks database readiness; it does not check broker, providers or
  frontend health.
- `/api/v1/system/database/health` reports database connectivity.
- Streaming counters are in-process and are not exported.
- There is no Prometheus scrape endpoint, metrics aggregation, structured-log
  pipeline, alert rule set, or notification integration configured here.

Do not configure Prometheus to scrape a nonexistent `/metrics` endpoint or
interpret a successful liveness response as overall system health.

## Production implementation checklist

Instrument and expose bounded-cardinality metrics for request count/latency and
status, database connection/latency/storage, broker publish/consume/ACK failures
and queue/consumer lag, provider request outcomes/latency/freshness, and
application resource saturation. Avoid labels containing user IDs, event IDs,
tokens, raw URLs, or other unbounded/sensitive values.

Use structured logs with correlation identifiers and explicit redaction.
Exclude passwords, authorization headers, cookies, tokens, database URLs and
provider secrets. Set retention and access controls before sending logs to an
external system.

Create actionable alerts with an owner and runbook for:

- Repeated readiness failure and elevated API 5xx/latency.
- Database saturation, storage exhaustion, and failed migrations.
- Broker unavailable, growing backlog, repeated delivery failures, or
  dead-letter growth.
- Provider timeout/error rates and stale data beyond the provider-specific
  freshness objective.
- Missing/failed backups and failed restore verification.
- Certificate approaching expiry and unexpected HTTPS failure.
- Resource pressure that threatens service availability.

Thresholds and service objectives must be established from the real deployment;
no values are claimed here. Test alert delivery and recovery actions in staging.

## Verification status

No Prometheus-compatible exporter, production alert, notification channel, or
live broker/database/provider monitoring integration was available in this
verification. Monitoring is a release blocker, not a feature claim.
