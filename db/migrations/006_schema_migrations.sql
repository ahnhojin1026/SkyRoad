CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

INSERT INTO schema_migrations (version, name)
VALUES
    ('001', '001_initial_schema.sql'),
    ('002', '002_ingestion_runs.sql'),
    ('003', '003_flight_operations.sql'),
    ('004', '004_airline_identity.sql'),
    ('005', '005_airline_match_candidates.sql'),
    ('006', '006_schema_migrations.sql')
ON CONFLICT (version) DO NOTHING;
