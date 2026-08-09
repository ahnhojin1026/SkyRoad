-- Capacity atlas domain: aggregate scheduled services, equipment and cabin supply.

CREATE TABLE location_groups (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    group_type TEXT NOT NULL CHECK (group_type IN ('city', 'metro', 'airport_group', 'region')),
    name TEXT NOT NULL,
    country_code CHAR(2),
    timezone TEXT,
    source_id BIGINT REFERENCES data_sources(id),
    confidence NUMERIC(4,3) NOT NULL DEFAULT 0.800 CHECK (confidence >= 0 AND confidence <= 1),
    UNIQUE (group_type, name, country_code)
);

CREATE TABLE location_group_members (
    location_group_id BIGINT NOT NULL REFERENCES location_groups(id) ON DELETE CASCADE,
    airport_id BIGINT NOT NULL REFERENCES airports(id),
    valid_from DATE,
    valid_to DATE,
    source_id BIGINT REFERENCES data_sources(id),
    PRIMARY KEY (location_group_id, airport_id),
    CHECK (valid_to IS NULL OR valid_from IS NULL OR valid_to >= valid_from)
);

CREATE TABLE scheduled_services (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    origin_location_group_id BIGINT NOT NULL REFERENCES location_groups(id),
    destination_location_group_id BIGINT NOT NULL REFERENCES location_groups(id),
    service_type TEXT NOT NULL DEFAULT 'passenger' CHECK (service_type IN ('passenger', 'cargo', 'mixed', 'unknown')),
    frequency_unit TEXT NOT NULL DEFAULT 'per_week' CHECK (frequency_unit IN ('per_week', 'per_day', 'per_month', 'unknown')),
    frequency NUMERIC(8,2) NOT NULL CHECK (frequency >= 0),
    is_direct BOOLEAN NOT NULL DEFAULT TRUE,
    valid_from DATE NOT NULL,
    valid_to DATE NOT NULL,
    season TEXT,
    launch_note TEXT,
    source_id BIGINT REFERENCES data_sources(id),
    confidence NUMERIC(4,3) NOT NULL DEFAULT 0.500 CHECK (confidence >= 0 AND confidence <= 1),
    estimation_status TEXT NOT NULL DEFAULT 'reported' CHECK (estimation_status IN ('reported', 'inferred', 'estimated', 'unknown')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (origin_location_group_id <> destination_location_group_id),
    CHECK (valid_to >= valid_from)
);

CREATE TABLE scheduled_service_airlines (
    scheduled_service_id BIGINT NOT NULL REFERENCES scheduled_services(id) ON DELETE CASCADE,
    airline_id BIGINT NOT NULL REFERENCES airlines(id),
    role TEXT NOT NULL DEFAULT 'operating' CHECK (role IN ('operating', 'marketing', 'participating', 'unknown')),
    source_id BIGINT REFERENCES data_sources(id),
    confidence NUMERIC(4,3) NOT NULL DEFAULT 0.500 CHECK (confidence >= 0 AND confidence <= 1),
    PRIMARY KEY (scheduled_service_id, airline_id, role)
);

CREATE TABLE scheduled_service_stops (
    scheduled_service_id BIGINT NOT NULL REFERENCES scheduled_services(id) ON DELETE CASCADE,
    stop_sequence SMALLINT NOT NULL CHECK (stop_sequence > 0),
    location_group_id BIGINT REFERENCES location_groups(id),
    airport_id BIGINT REFERENCES airports(id),
    note TEXT,
    PRIMARY KEY (scheduled_service_id, stop_sequence),
    CHECK (location_group_id IS NOT NULL OR airport_id IS NOT NULL)
);

CREATE TABLE cabin_configurations (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    airline_id BIGINT NOT NULL REFERENCES airlines(id),
    aircraft_type_id BIGINT NOT NULL REFERENCES aircraft_types(id),
    valid_from DATE NOT NULL,
    valid_to DATE NOT NULL,
    first_class_seats SMALLINT NOT NULL DEFAULT 0 CHECK (first_class_seats >= 0),
    business_class_seats SMALLINT NOT NULL DEFAULT 0 CHECK (business_class_seats >= 0),
    premium_economy_seats SMALLINT NOT NULL DEFAULT 0 CHECK (premium_economy_seats >= 0),
    economy_class_seats SMALLINT NOT NULL DEFAULT 0 CHECK (economy_class_seats >= 0),
    total_seats SMALLINT GENERATED ALWAYS AS (first_class_seats + business_class_seats + premium_economy_seats + economy_class_seats) STORED,
    source_id BIGINT REFERENCES data_sources(id),
    confidence NUMERIC(4,3) NOT NULL DEFAULT 0.500 CHECK (confidence >= 0 AND confidence <= 1),
    estimation_status TEXT NOT NULL DEFAULT 'estimated' CHECK (estimation_status IN ('reported', 'inferred', 'estimated', 'unknown')),
    UNIQUE (airline_id, aircraft_type_id, valid_from, valid_to),
    CHECK (valid_to >= valid_from)
);

CREATE TABLE scheduled_service_equipment (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    scheduled_service_id BIGINT NOT NULL REFERENCES scheduled_services(id) ON DELETE CASCADE,
    aircraft_type_id BIGINT NOT NULL REFERENCES aircraft_types(id),
    frequency NUMERIC(8,2) NOT NULL CHECK (frequency >= 0),
    valid_from DATE NOT NULL,
    valid_to DATE NOT NULL,
    source_id BIGINT REFERENCES data_sources(id),
    confidence NUMERIC(4,3) NOT NULL DEFAULT 0.400 CHECK (confidence >= 0 AND confidence <= 1),
    estimation_status TEXT NOT NULL DEFAULT 'estimated' CHECK (estimation_status IN ('reported', 'inferred', 'estimated', 'unknown')),
    CHECK (valid_to >= valid_from)
);

CREATE TABLE capacity_observations (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    scheduled_service_id BIGINT NOT NULL REFERENCES scheduled_services(id) ON DELETE CASCADE,
    observation_period_start DATE NOT NULL,
    observation_period_end DATE NOT NULL,
    frequency NUMERIC(8,2) NOT NULL CHECK (frequency >= 0),
    first_class_seats_per_flight NUMERIC(8,2) NOT NULL DEFAULT 0 CHECK (first_class_seats_per_flight >= 0),
    business_class_seats_per_flight NUMERIC(8,2) NOT NULL DEFAULT 0 CHECK (business_class_seats_per_flight >= 0),
    premium_economy_seats_per_flight NUMERIC(8,2) NOT NULL DEFAULT 0 CHECK (premium_economy_seats_per_flight >= 0),
    economy_class_seats_per_flight NUMERIC(8,2) NOT NULL DEFAULT 0 CHECK (economy_class_seats_per_flight >= 0),
    source_id BIGINT REFERENCES data_sources(id),
    confidence NUMERIC(4,3) NOT NULL DEFAULT 0.400 CHECK (confidence >= 0 AND confidence <= 1),
    estimation_status TEXT NOT NULL DEFAULT 'estimated' CHECK (estimation_status IN ('reported', 'inferred', 'estimated', 'unknown')),
    method TEXT NOT NULL DEFAULT 'frequency_x_cabin_configuration',
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (observation_period_end >= observation_period_start)
);

CREATE INDEX scheduled_services_validity_idx ON scheduled_services (valid_from, valid_to);
CREATE INDEX scheduled_services_locations_idx ON scheduled_services (origin_location_group_id, destination_location_group_id);
CREATE INDEX service_airlines_airline_idx ON scheduled_service_airlines (airline_id);
CREATE INDEX service_equipment_service_idx ON scheduled_service_equipment (scheduled_service_id, valid_from, valid_to);
CREATE INDEX capacity_observations_service_period_idx ON capacity_observations (scheduled_service_id, observation_period_start, observation_period_end);
