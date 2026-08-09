ALTER TABLE airlines
    ADD CONSTRAINT airlines_legal_commercial_unique UNIQUE (legal_name, commercial_name);

CREATE TABLE airline_aliases (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    airline_id BIGINT NOT NULL REFERENCES airlines(id),
    alias TEXT NOT NULL,
    alias_type TEXT NOT NULL CHECK (alias_type IN ('brand', 'legal', 'former', 'translated', 'short_name', 'callsign_name')),
    language_code TEXT,
    normalized_value TEXT NOT NULL,
    valid_from DATE,
    valid_to DATE,
    source_id BIGINT REFERENCES data_sources(id),
    confidence NUMERIC(4,3) NOT NULL DEFAULT 0.800 CHECK (confidence >= 0 AND confidence <= 1),
    UNIQUE (airline_id, normalized_value, alias_type),
    CHECK (valid_to IS NULL OR valid_from IS NULL OR valid_to >= valid_from)
);

CREATE TABLE airline_relationships (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    from_airline_id BIGINT NOT NULL REFERENCES airlines(id),
    to_airline_id BIGINT NOT NULL REFERENCES airlines(id),
    relationship_type TEXT NOT NULL CHECK (relationship_type IN ('parent', 'subsidiary', 'brand_of', 'merged_into', 'alliance_member')),
    valid_from DATE,
    valid_to DATE,
    source_id BIGINT REFERENCES data_sources(id),
    confidence NUMERIC(4,3) NOT NULL DEFAULT 0.800 CHECK (confidence >= 0 AND confidence <= 1),
    CHECK (from_airline_id <> to_airline_id),
    CHECK (valid_to IS NULL OR valid_from IS NULL OR valid_to >= valid_from),
    UNIQUE (from_airline_id, to_airline_id, relationship_type, valid_from)
);

CREATE TABLE airline_identity_reviews (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    candidate_name TEXT,
    candidate_identifier_namespace TEXT,
    candidate_identifier_value TEXT,
    candidate_airline_id BIGINT REFERENCES airlines(id),
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected')),
    reason TEXT,
    evidence_source_id BIGINT REFERENCES data_sources(id),
    reviewed_by TEXT,
    reviewed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX airline_aliases_normalized_idx ON airline_aliases (normalized_value);
CREATE INDEX airline_relationships_from_idx ON airline_relationships (from_airline_id, relationship_type);
CREATE INDEX airline_reviews_status_idx ON airline_identity_reviews (status, created_at);
