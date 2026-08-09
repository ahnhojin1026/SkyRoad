-- Airport-level legs for global services. City/metro groups remain the discovery layer.

CREATE TABLE service_legs (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    scheduled_service_id BIGINT NOT NULL REFERENCES scheduled_services(id) ON DELETE CASCADE,
    leg_sequence SMALLINT NOT NULL CHECK (leg_sequence > 0),
    origin_airport_id BIGINT NOT NULL REFERENCES airports(id),
    destination_airport_id BIGINT NOT NULL REFERENCES airports(id),
    frequency NUMERIC(8,2) NOT NULL CHECK (frequency >= 0),
    is_operated_segment BOOLEAN NOT NULL DEFAULT TRUE,
    valid_from DATE NOT NULL,
    valid_to DATE NOT NULL,
    source_id BIGINT REFERENCES data_sources(id),
    confidence NUMERIC(4,3) NOT NULL DEFAULT 0.500 CHECK (confidence >= 0 AND confidence <= 1),
    estimation_status TEXT NOT NULL DEFAULT 'reported' CHECK (estimation_status IN ('reported', 'inferred', 'estimated', 'unknown')),
    note TEXT,
    UNIQUE (scheduled_service_id, leg_sequence),
    CHECK (origin_airport_id <> destination_airport_id),
    CHECK (valid_to >= valid_from)
);

CREATE INDEX service_legs_airports_idx ON service_legs (origin_airport_id, destination_airport_id);
CREATE INDEX service_legs_service_idx ON service_legs (scheduled_service_id, leg_sequence);
