# ADR-004: Observed flights are separate from schedules

- Status: Accepted
- Date: 2026-08-09

## Decision

Observed flights are stored in `flight_operations` and are never written into `flight_schedules`. A canonical operation may reference a route, aircraft, or airline only when those relationships are resolved with evidence.

The raw provider response is preserved separately, while the canonical operation stores the normalized flight-level facts needed by the product.

## Semantics

- `first_seen_at` and `last_seen_at` describe the observed track window.
- `actual_departure_at` and `actual_arrival_at` are populated only when the source supports that interpretation.
- `observed` describes what the source observed; it does not mean every operational fact is known.
- Airport fields prefixed by `est` in the source are treated as inferred, not confirmed schedule facts.

## Consequences

- Missing origin/destination is valid and must not be replaced with a guessed airport.
- A source record key and raw snapshot URI make ingestion replayable.
- Coverage, receiver visibility, and source limitations must be shown in product documentation.
