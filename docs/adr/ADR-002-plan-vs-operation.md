# ADR-002: Separate planned schedules from actual operations

- Status: Accepted
- Date: 2026-08-09

## Decision

Planned flight schedules and observed/actual flight operations are separate domain concepts and will use separate tables and APIs.

`flight_schedules` represents an airline's published plan for a validity interval. A future implementation of `flight_operations` will represent observed or confirmed activity, including actual times and operational status.

## Rationale

The same calendar date can have both a published schedule and an actual outcome. Treating the difference as only a past/current distinction would lose cancellations, delays, diversions, incomplete observation, and later schedule corrections.

## Consequences

- The first migration contains schedules only.
- Schedule and operation counts must not be silently combined.
- APIs and visualizations must label planned, observed, inferred, and unknown values explicitly.
