CREATE TABLE scheduled_flight_endpoints (
    scheduled_flight_id BIGINT NOT NULL REFERENCES scheduled_flights(id) ON DELETE CASCADE,
    scheduled_service_id BIGINT NOT NULL,
    endpoint_role TEXT NOT NULL CHECK (endpoint_role IN ('origin', 'destination')),
    airport_id BIGINT NOT NULL,
    source_id BIGINT REFERENCES data_sources(id),
    confidence NUMERIC(4,3) NOT NULL DEFAULT 0.700 CHECK (confidence >= 0 AND confidence <= 1),
    PRIMARY KEY (scheduled_flight_id, endpoint_role),
    FOREIGN KEY (scheduled_service_id, endpoint_role, airport_id)
        REFERENCES scheduled_service_endpoints (scheduled_service_id, endpoint_role, airport_id)
);

CREATE INDEX scheduled_flight_endpoints_airport_idx
    ON scheduled_flight_endpoints (airport_id, endpoint_role);
