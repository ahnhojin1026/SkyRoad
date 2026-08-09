CREATE TABLE aircraft_types (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    manufacturer TEXT,
    model TEXT NOT NULL,
    source_id BIGINT REFERENCES data_sources(id),
    UNIQUE (manufacturer, model)
);

CREATE TABLE aircraft (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    icao24 TEXT NOT NULL UNIQUE,
    registration TEXT,
    aircraft_type_id BIGINT REFERENCES aircraft_types(id),
    operator_airline_id BIGINT REFERENCES airlines(id),
    owner_airline_id BIGINT REFERENCES airlines(id),
    source_id BIGINT REFERENCES data_sources(id),
    first_seen_at TIMESTAMPTZ,
    last_seen_at TIMESTAMPTZ
);

CREATE TABLE flight_operations (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_id BIGINT NOT NULL REFERENCES data_sources(id),
    source_record_key TEXT NOT NULL,
    aircraft_id BIGINT REFERENCES aircraft(id),
    operating_airline_id BIGINT REFERENCES airlines(id),
    route_id BIGINT REFERENCES routes(id),
    origin_airport_id BIGINT REFERENCES airports(id),
    destination_airport_id BIGINT REFERENCES airports(id),
    callsign TEXT,
    first_seen_at TIMESTAMPTZ,
    last_seen_at TIMESTAMPTZ,
    actual_departure_at TIMESTAMPTZ,
    actual_arrival_at TIMESTAMPTZ,
    operation_direction TEXT NOT NULL CHECK (operation_direction IN ('arrival', 'departure', 'unknown')),
    observation_status TEXT NOT NULL DEFAULT 'observed' CHECK (observation_status IN ('observed', 'inferred', 'unknown')),
    estimation_status TEXT NOT NULL DEFAULT 'inferred' CHECK (estimation_status IN ('reported', 'inferred', 'estimated', 'unknown')),
    confidence NUMERIC(4,3) NOT NULL DEFAULT 0.600 CHECK (confidence >= 0 AND confidence <= 1),
    raw_snapshot_uri TEXT,
    source_observed_at TIMESTAMPTZ,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (source_id, source_record_key),
    CHECK (last_seen_at IS NULL OR first_seen_at IS NULL OR last_seen_at >= first_seen_at),
    CHECK (actual_arrival_at IS NULL OR actual_departure_at IS NULL OR actual_arrival_at >= actual_departure_at)
);

CREATE TABLE data_quality_issues (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    entity_type TEXT NOT NULL,
    entity_id BIGINT,
    source_id BIGINT REFERENCES data_sources(id),
    issue_code TEXT NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('info', 'warning', 'error')),
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    detected_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    resolved_at TIMESTAMPTZ
);

CREATE INDEX aircraft_icao24_idx ON aircraft (icao24);
CREATE INDEX operations_time_idx ON flight_operations (first_seen_at, last_seen_at);
CREATE INDEX operations_route_idx ON flight_operations (route_id, first_seen_at);
CREATE INDEX operations_airport_time_idx ON flight_operations (origin_airport_id, destination_airport_id, first_seen_at);
CREATE INDEX operations_source_key_idx ON flight_operations (source_id, source_record_key);
CREATE INDEX quality_issues_entity_idx ON data_quality_issues (entity_type, entity_id, severity);
