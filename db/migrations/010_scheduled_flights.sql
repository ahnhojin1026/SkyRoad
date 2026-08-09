-- Flight-number level schedule records, including codeshare numbers.

CREATE TABLE scheduled_flights (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    scheduled_service_id BIGINT NOT NULL REFERENCES scheduled_services(id) ON DELETE CASCADE,
    service_leg_id BIGINT REFERENCES service_legs(id) ON DELETE SET NULL,
    operating_airline_id BIGINT NOT NULL REFERENCES airlines(id),
    operating_flight_number TEXT NOT NULL,
    departure_local_time TIME NOT NULL,
    arrival_local_time TIME NOT NULL,
    departure_timezone TEXT NOT NULL,
    arrival_timezone TEXT NOT NULL,
    days_of_week SMALLINT[] NOT NULL,
    valid_from DATE NOT NULL,
    valid_to DATE NOT NULL,
    aircraft_type_code TEXT,
    source_id BIGINT REFERENCES data_sources(id),
    confidence NUMERIC(4,3) NOT NULL DEFAULT 0.700 CHECK (confidence >= 0 AND confidence <= 1),
    estimation_status TEXT NOT NULL DEFAULT 'reported' CHECK (estimation_status IN ('reported', 'inferred', 'estimated', 'unknown')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (operating_airline_id, operating_flight_number, valid_from, valid_to, departure_local_time),
    CHECK (valid_to >= valid_from),
    CHECK (cardinality(days_of_week) > 0),
    CHECK (days_of_week <@ ARRAY[1,2,3,4,5,6,7]::SMALLINT[])
);

CREATE TABLE scheduled_flight_marketing (
    scheduled_flight_id BIGINT NOT NULL REFERENCES scheduled_flights(id) ON DELETE CASCADE,
    marketing_airline_id BIGINT NOT NULL REFERENCES airlines(id),
    marketing_flight_number TEXT NOT NULL,
    source_id BIGINT REFERENCES data_sources(id),
    confidence NUMERIC(4,3) NOT NULL DEFAULT 0.700 CHECK (confidence >= 0 AND confidence <= 1),
    PRIMARY KEY (scheduled_flight_id, marketing_airline_id, marketing_flight_number)
);

CREATE INDEX scheduled_flights_service_idx ON scheduled_flights (scheduled_service_id, valid_from, valid_to);
CREATE INDEX scheduled_flights_airline_idx ON scheduled_flights (operating_airline_id, operating_flight_number);
