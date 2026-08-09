CREATE TABLE scheduled_service_endpoints (
    scheduled_service_id BIGINT NOT NULL REFERENCES scheduled_services(id) ON DELETE CASCADE,
    endpoint_role TEXT NOT NULL CHECK (endpoint_role IN ('origin', 'destination')),
    airport_id BIGINT NOT NULL REFERENCES airports(id),
    source_id BIGINT REFERENCES data_sources(id),
    confidence NUMERIC(4,3) NOT NULL DEFAULT 0.600 CHECK (confidence >= 0 AND confidence <= 1),
    PRIMARY KEY (scheduled_service_id, endpoint_role, airport_id)
);

CREATE INDEX service_endpoints_airport_idx ON scheduled_service_endpoints (airport_id, endpoint_role);
