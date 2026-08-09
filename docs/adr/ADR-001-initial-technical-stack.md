# ADR-001: Initial technical stack

- Status: Accepted
- Date: 2026-08-09

## Decision

Sky Road starts as a modular application with a PostgreSQL + PostGIS canonical data store and a separate raw-data storage boundary.

The first implementation keeps the domain schema and ingestion contracts independent from the web framework. Analytical storage beyond PostgreSQL will be introduced only when measured query volume or dataset size requires it.

## Rationale

- PostgreSQL provides transactions, constraints, temporal fields, and a mature ecosystem for administrative workflows.
- PostGIS supports airport and route geospatial queries without introducing a second system in the first milestone.
- A raw-data boundary preserves the ability to replay and reprocess source snapshots.
- Delaying a dedicated OLAP database reduces operational complexity while the domain model is still being validated.

## Consequences

- Initial reporting queries use PostgreSQL tables and indexes.
- Raw snapshots must not be discarded after normalization.
- Future ingestion workers and analytical stores must consume canonical contracts rather than couple directly to the web UI.
