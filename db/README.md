# Database setup

The first vertical slice uses PostgreSQL with PostGIS.

Apply the files in this order:

```text
db/migrations/001_initial_schema.sql
db/migrations/002_ingestion_runs.sql
db/migrations/003_flight_operations.sql
db/migrations/004_airline_identity.sql
db/migrations/005_airline_match_candidates.sql
db/seed/001_sample_asia.sql
db/seed/002_airlines_curated.sql
```

For example, in a local PostgreSQL database with PostGIS enabled:

```sh
psql "$DATABASE_URL" -f db/migrations/001_initial_schema.sql
psql "$DATABASE_URL" -f db/seed/001_sample_asia.sql
```

The seed is an illustrative development fixture. It is not a factual production dataset and must not be presented as verified airline schedule data.

The migration assumes the database role can create the `postgis` extension. In managed PostgreSQL, enable PostGIS through the provider first if extension creation is restricted.

For an existing running Compose database, apply new migrations with:

```sh
docker compose run --rm migration
```

The runner keeps applied versions in `schema_migrations` and is safe to run repeatedly.
