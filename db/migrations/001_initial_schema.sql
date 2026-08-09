-- Sky Road initial canonical schema
-- Planned schedules are intentionally separate from future flight operations.

CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE data_sources (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    provider TEXT NOT NULL,
    name TEXT NOT NULL,
    source_type TEXT NOT NULL CHECK (source_type IN ('official', 'open_dataset', 'commercial', 'observed', 'manual')),
    source_url TEXT,
    license_name TEXT,
    license_url TEXT,
    attribution_text TEXT,
    redistribution_allowed BOOLEAN,
    commercial_use_allowed BOOLEAN,
    derivative_data_allowed BOOLEAN,
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (provider, name)
);

CREATE TABLE airlines (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    legal_name TEXT NOT NULL,
    commercial_name TEXT NOT NULL,
    country_code CHAR(2),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'inactive', 'unknown')),
    valid_from DATE,
    valid_to DATE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (valid_to IS NULL OR valid_from IS NULL OR valid_to >= valid_from)
);

CREATE TABLE airline_identifiers (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    airline_id BIGINT NOT NULL REFERENCES airlines(id),
    namespace TEXT NOT NULL CHECK (namespace IN ('iata', 'icao', 'callsign', 'local', 'other')),
    value TEXT NOT NULL,
    valid_from DATE,
    valid_to DATE,
    source_id BIGINT REFERENCES data_sources(id),
    confidence NUMERIC(4,3) NOT NULL DEFAULT 1.000 CHECK (confidence >= 0 AND confidence <= 1),
    UNIQUE (namespace, value, valid_from),
    CHECK (valid_to IS NULL OR valid_from IS NULL OR valid_to >= valid_from)
);

CREATE TABLE airports (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name TEXT NOT NULL,
    city_name TEXT,
    country_code CHAR(2),
    timezone TEXT NOT NULL,
    location GEOGRAPHY(POINT, 4326),
    elevation_m INTEGER,
    airport_type TEXT NOT NULL DEFAULT 'airport' CHECK (airport_type IN ('airport', 'heliport', 'seaplane_base', 'closed', 'unknown')),
    valid_from DATE,
    valid_to DATE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (valid_to IS NULL OR valid_from IS NULL OR valid_to >= valid_from)
);

CREATE TABLE airport_identifiers (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    airport_id BIGINT NOT NULL REFERENCES airports(id),
    namespace TEXT NOT NULL CHECK (namespace IN ('iata', 'icao', 'local', 'faa', 'other')),
    value TEXT NOT NULL,
    valid_from DATE,
    valid_to DATE,
    source_id BIGINT REFERENCES data_sources(id),
    confidence NUMERIC(4,3) NOT NULL DEFAULT 1.000 CHECK (confidence >= 0 AND confidence <= 1),
    UNIQUE (namespace, value, valid_from),
    CHECK (valid_to IS NULL OR valid_from IS NULL OR valid_to >= valid_from)
);

CREATE TABLE routes (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    origin_airport_id BIGINT NOT NULL REFERENCES airports(id),
    destination_airport_id BIGINT NOT NULL REFERENCES airports(id),
    distance_km NUMERIC(8,2),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (origin_airport_id, destination_airport_id),
    CHECK (origin_airport_id <> destination_airport_id),
    CHECK (distance_km IS NULL OR distance_km > 0)
);

CREATE TABLE flight_schedules (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    route_id BIGINT NOT NULL REFERENCES routes(id),
    operating_airline_id BIGINT NOT NULL REFERENCES airlines(id),
    marketing_airline_id BIGINT REFERENCES airlines(id),
    flight_number TEXT NOT NULL,
    departure_local_time TIME NOT NULL,
    arrival_local_time TIME NOT NULL,
    departure_timezone TEXT NOT NULL,
    arrival_timezone TEXT NOT NULL,
    valid_from DATE NOT NULL,
    valid_to DATE NOT NULL,
    days_of_week SMALLINT[] NOT NULL,
    aircraft_type_code TEXT,
    service_type TEXT NOT NULL DEFAULT 'passenger' CHECK (service_type IN ('passenger', 'cargo', 'mixed', 'unknown')),
    source_id BIGINT REFERENCES data_sources(id),
    confidence NUMERIC(4,3) NOT NULL DEFAULT 0.500 CHECK (confidence >= 0 AND confidence <= 1),
    estimation_status TEXT NOT NULL DEFAULT 'reported' CHECK (estimation_status IN ('reported', 'inferred', 'estimated', 'unknown')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (valid_to >= valid_from),
    CHECK (cardinality(days_of_week) > 0),
    CHECK (days_of_week <@ ARRAY[1,2,3,4,5,6,7]::SMALLINT[])
);

CREATE TABLE provenance_records (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    entity_type TEXT NOT NULL CHECK (entity_type IN ('airline', 'airline_identifier', 'airport', 'airport_identifier', 'route', 'flight_schedule')),
    entity_id BIGINT NOT NULL,
    source_id BIGINT NOT NULL REFERENCES data_sources(id),
    source_record_key TEXT,
    raw_snapshot_uri TEXT,
    source_observed_at TIMESTAMPTZ,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    transformation_version TEXT,
    evidence_note TEXT
);

CREATE INDEX airports_location_gix ON airports USING GIST (location);
CREATE INDEX routes_origin_idx ON routes (origin_airport_id);
CREATE INDEX routes_destination_idx ON routes (destination_airport_id);
CREATE INDEX schedules_route_validity_idx ON flight_schedules (route_id, valid_from, valid_to);
CREATE INDEX schedules_operating_airline_idx ON flight_schedules (operating_airline_id, valid_from, valid_to);
CREATE INDEX provenance_entity_idx ON provenance_records (entity_type, entity_id);
