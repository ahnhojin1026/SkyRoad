CREATE TABLE ingestion_runs (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_id BIGINT NOT NULL REFERENCES data_sources(id),
    started_at TIMESTAMPTZ NOT NULL,
    completed_at TIMESTAMPTZ,
    status TEXT NOT NULL CHECK (status IN ('running', 'completed', 'failed')),
    input_uri TEXT NOT NULL,
    checksum TEXT NOT NULL,
    byte_count BIGINT,
    record_count INTEGER,
    imported_count INTEGER,
    skipped_count INTEGER,
    error_message TEXT
);

CREATE INDEX ingestion_runs_source_started_idx ON ingestion_runs (source_id, started_at DESC);
