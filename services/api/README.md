# Sky Road API

The first API is a read-only FastAPI service over the canonical PostgreSQL schema.

## Run locally

From the repository root:

```sh
docker compose up --build
```

Then open:

- `http://localhost:8000/health`
- `http://localhost:8000/docs`
- `http://localhost:8000/airlines`
- `http://localhost:8000/airports`
- `http://localhost:8000/airports?q=Incheon&limit=10`
- `http://localhost:8000/airlines/1`
- `http://localhost:8000/airline-identity-reviews?status=pending`
- `http://localhost:8000/operations/5/airline-candidates`

Development-only admin actions use `X-Admin-Token: dev-admin-token` in the local Compose setup. Replace this token before any shared deployment.

Example approval request:

```sh
curl -X POST http://localhost:8000/airline-identity-reviews/1/approve \
  -H 'Content-Type: application/json' \
  -H 'X-Admin-Token: dev-admin-token' \
  -d '{"airline_id": 1, "reviewed_by": "local-admin"}'
```
- `http://localhost:8000/routes`
- `http://localhost:8000/routes/1/schedules`
- `http://localhost:8000/operations?airport_icao=RKSI&limit=20`

The database initialization scripts run only when the PostgreSQL volume is created for the first time. To rebuild the sample database after changing the schema or seed:

```sh
docker compose down -v
docker compose up --build
```

The API intentionally has no write endpoints yet. Data changes currently happen through migrations and seed/ingestion workflows.
