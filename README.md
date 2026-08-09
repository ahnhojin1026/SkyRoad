# SkyRoad
The shape of the world's skies.

## Local API

The first read-only API runs with PostgreSQL/PostGIS through Docker Compose:

```sh
docker compose up --build
```

After startup:

- API health: http://localhost:8000/health
- Swagger UI: http://localhost:8000/docs
- Routes: http://localhost:8000/routes

Import the current OurAirports airport dataset into the local database:

```sh
docker compose run --rm ingestion
```

See [database setup](db/README.md) and [API setup](services/api/README.md) for details.

Run automated checks:

```sh
docker compose run --rm ingestion pytest -q
docker compose run --rm api pytest -q
```
