# ADR-006: Callsign matching requires reviewable evidence

- Status: Accepted
- Date: 2026-08-09

## Decision

When an observed callsign begins with a unique three-letter ICAO operator designator, ingestion creates an `airline_match_candidates` row with method `callsign_icao_prefix` and status `proposed`. It does not automatically set `flight_operations.operating_airline_id`.

An administrator may approve or reject an identity review. Approval may add the identifier/alias and promote matching proposed operation candidates to accepted operating-airline relationships.

## Rationale

Callsign prefixes are useful evidence but can be incomplete, stale, malformed, or affected by operational exceptions. Keeping the proposal separate prevents a plausible string match from becoming an untraceable fact.

## Security

Review mutations require the `X-Admin-Token` header. The development Compose token is intentionally local-only and must be replaced before any shared deployment.
