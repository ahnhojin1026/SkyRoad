# ADR-003: UTC instants plus IANA local time zones

- Status: Accepted
- Date: 2026-08-09

## Decision

Sky Road stores event instants as UTC-capable timestamps and stores the origin and destination IANA time-zone identifiers alongside local clock values supplied by the source.

For a schedule, the local departure and arrival clock times are part of the schedule rule. When a concrete occurrence is materialized, it must also have a UTC instant calculated using the relevant IANA time-zone rules.

## Rationale

- Fixed offsets such as `+09:00` cannot represent historical or future daylight-saving and political time-zone changes.
- Departure and arrival can occur on different local dates.
- Keeping local source values supports faithful display and auditing; UTC supports ordering and cross-region comparison.

## Consequences

- Time-zone columns use IANA identifiers such as `Asia/Seoul`.
- Schedule validity uses dates and local times; concrete operations use UTC instants.
- The time-zone database version used during materialization should be recorded when concrete occurrences are generated.
