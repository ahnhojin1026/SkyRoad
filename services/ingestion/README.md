# Ingestion workers

The first adapter imports the daily OurAirports `airports.csv` dump.

It performs four operations:

1. Downloads and preserves a raw CSV snapshot under `data/raw/`.
2. Records the checksum and run status in `ingestion_runs`.
3. Upserts airport records and their IATA/ICAO/source identifiers.
4. Adds provenance records pointing back to the raw snapshot.

Run it from the repository root:

```sh
docker compose run --rm ingestion
```

The adapter intentionally imports airport-like facilities only. It derives an IANA timezone from coordinates because the source file does not provide one; this derivation is recorded in provenance notes.

OurAirports publishes the data as public domain, but the source and attribution are retained in `data_sources` and API responses.

## OpenSky observed flights

The OpenSky adapter is fail-closed for network use. It requires written permission/license to be acknowledged explicitly:

```sh
OPENSKY_LICENSE_APPROVED=true \
OPENSKY_ACCESS_TOKEN=... \
docker compose run --rm ingestion python -m app.opensky \
  --airport RKSI --begin 2026-08-08 --end 2026-08-08
```

For local schema and parser testing, use the fixture without network access:

```sh
docker compose run --rm ingestion python -m app.opensky \
  --airport RKSI --begin 2026-08-08 --end 2026-08-08 \
  --fixture /app/fixtures/opensky_sample.json
```

## Reviewed scheduled flight CSV

The flight-number loader is offline and only reads a reviewed CSV snapshot.
It resolves operating and marketing airlines against the canonical airline
registry, preserves codeshares, and is idempotent by `source_record_key`.

```sh
docker compose run --rm ingestion \
  python -m app.scheduled_flights_loader /app/fixtures/scheduled_flights_sample.csv
```

Unknown airline codes fail the load instead of being silently discarded.

The repository fixture is synthetic test data. It must not be presented as an
official airline schedule, even though it uses the example `KE907` route.
Before loading real data, run the no-write preflight check:

```sh
docker compose run --rm ingestion python -m app.preflight \
  /path/to/airlines.csv /path/to/scheduled_services.csv /path/to/scheduled_flights.csv
```

Flight rows should reference services by `scheduled_service_source_record_key`
so imports remain portable across databases. Numeric database IDs are kept as
a backwards-compatible development option only.

The preceding layers can be loaded independently:

```sh
docker compose run --rm ingestion python -m app.airline_registry /app/fixtures/airlines_registry_sample.csv
docker compose run --rm ingestion python -m app.scheduled_service_loader /app/fixtures/scheduled_services_sample.csv
docker compose run --rm ingestion python -m app.cabin_registry /app/fixtures/cabin_registry_official_sample.csv
```

The cabin fixture contains only values visible in official airline material.
JAL is intentionally not populated with seat totals until an official page
provides machine-verifiable figures; missing values are not estimated.
