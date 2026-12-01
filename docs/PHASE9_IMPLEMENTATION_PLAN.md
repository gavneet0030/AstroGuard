# Phase 9 Implementation Plan

## Evidence status

The repository contains [the Phase 9 preflight report](../artifacts/phase9_preflight_20261118_223216/PHASE9_PREFLIGHT.txt)
and [the Phase 9 discovery report](../artifacts/phase9_discovery_20261122_230953/PHASE9_DISCOVERY.txt).
Those reports provide repository and architecture inventory evidence, but they do not
define a historical feature specification. The scope below is therefore a
documented recommendation, not an asserted historical Phase 9 contract.

## Proposed scope

Phase 9 should complete integration across the existing platform:

- unify frontend API base URL configuration;
- surface verified backend and database health in the dashboard;
- preserve explicit unavailable states for unconnected telemetry providers;
- ensure all mission workspaces use existing backend contracts;
- add focused integration tests for health and configuration behavior;
- document the resulting acceptance boundary.

## Acceptance criteria

- The dashboard reports `CONNECTED`, `DEGRADED`, or `NOT CONNECTED` from live
  `/health`, `/ready`, and database-health responses.
- No orbital, telemetry, anomaly, or model metric is presented as live when no
  provider or verified dataset backs it.
- Frontend configuration accepts the documented `NEXT_PUBLIC_ASTROGUARD_API_BASE_URL`
  value and remains compatible with `NEXT_PUBLIC_API_BASE_URL`.
- Phase 9 behavior is covered by executable tests.

## Implementation status

Discovery is complete. Implementation should remain limited to integration and
release-readiness gaps that are supported by existing code.
