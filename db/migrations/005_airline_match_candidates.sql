CREATE TABLE airline_match_candidates (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    operation_id BIGINT NOT NULL REFERENCES flight_operations(id) ON DELETE CASCADE,
    airline_id BIGINT NOT NULL REFERENCES airlines(id),
    match_method TEXT NOT NULL CHECK (match_method IN ('callsign_icao_prefix', 'manual', 'source_reported')),
    observed_value TEXT NOT NULL,
    confidence NUMERIC(4,3) NOT NULL CHECK (confidence >= 0 AND confidence <= 1),
    status TEXT NOT NULL DEFAULT 'proposed' CHECK (status IN ('proposed', 'accepted', 'rejected')),
    evidence JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    reviewed_by TEXT,
    reviewed_at TIMESTAMPTZ,
    UNIQUE (operation_id, airline_id, match_method)
);

CREATE INDEX airline_match_candidates_operation_idx ON airline_match_candidates (operation_id, status);
CREATE INDEX airline_match_candidates_airline_idx ON airline_match_candidates (airline_id, status);
