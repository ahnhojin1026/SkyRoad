# ADR-005: OpenSky is a gated observation source

- Status: Accepted
- Date: 2026-08-09

## Decision

Sky Road implements an OpenSky-compatible adapter behind explicit credentials and a source license gate. The adapter supports a local fixture mode for development and does not make OpenSky API usage a default application startup dependency.

The adapter uses short, bounded UTC windows, preserves raw responses, records request windows and checksums, and writes only normalized flight operations to PostgreSQL.

## Rationale

OpenSky provides observation-derived air traffic data, not commercial schedules, delays, cancellations, or passenger counts. Its current terms also require written permission for commercial use and operational REST API use.

## Consequences

- Production configuration must explicitly set `OPENSKY_LICENSE_APPROVED=true` and credentials.
- A missing approval flag fails closed before any network request.
- OpenSky data cannot be represented as complete global traffic; missing observations remain possible.
- A future licensed provider can implement the same operation ingestion contract.
