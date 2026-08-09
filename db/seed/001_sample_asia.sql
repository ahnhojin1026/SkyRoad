-- Minimal seed for the first vertical slice.
-- This is illustrative data for local development, not a production source.

INSERT INTO data_sources (
    provider, name, source_type, source_url, license_name, notes
) VALUES (
    'Sky Road', 'Initial curated fixture', 'manual', NULL, 'Internal development fixture',
    'Replace with source-specific licensing metadata before publication.'
);

INSERT INTO airlines (legal_name, commercial_name, country_code)
VALUES
    ('Korean Air Lines Co., Ltd.', 'Korean Air', 'KR'),
    ('All Nippon Airways Co., Ltd.', 'ANA', 'JP'),
    ('Singapore Airlines Limited', 'Singapore Airlines', 'SG');

INSERT INTO airline_identifiers (airline_id, namespace, value, source_id)
SELECT id, 'iata', code, (
    SELECT id FROM data_sources WHERE provider = 'Sky Road' AND name = 'Initial curated fixture'
)
FROM airlines
JOIN (VALUES ('Korean Air', 'KE'), ('ANA', 'NH'), ('Singapore Airlines', 'SQ')) AS codes(name, code)
  ON codes.name = airlines.commercial_name;

INSERT INTO airports (name, city_name, country_code, timezone, location)
VALUES
    ('Incheon International Airport', 'Seoul', 'KR', 'Asia/Seoul', ST_GeogFromText('SRID=4326;POINT(126.4505 37.4602)')),
    ('Narita International Airport', 'Tokyo', 'JP', 'Asia/Tokyo', ST_GeogFromText('SRID=4326;POINT(140.3929 35.7720)')),
    ('Singapore Changi Airport', 'Singapore', 'SG', 'Asia/Singapore', ST_GeogFromText('SRID=4326;POINT(103.9915 1.3644)'));

INSERT INTO airport_identifiers (airport_id, namespace, value, source_id)
SELECT id, 'iata', code, (
    SELECT id FROM data_sources WHERE provider = 'Sky Road' AND name = 'Initial curated fixture'
)
FROM airports
JOIN (VALUES ('Incheon International Airport', 'ICN'), ('Narita International Airport', 'NRT'), ('Singapore Changi Airport', 'SIN')) AS codes(name, code)
  ON codes.name = airports.name;

INSERT INTO routes (origin_airport_id, destination_airport_id, distance_km)
SELECT origin.id, destination.id, distance_km
FROM (VALUES
    ('ICN', 'NRT', 1260.0),
    ('NRT', 'ICN', 1260.0),
    ('ICN', 'SIN', 4660.0),
    ('SIN', 'ICN', 4660.0)
) AS seed(origin_code, destination_code, distance_km)
JOIN airport_identifiers origin_identifier
  ON origin_identifier.namespace = 'iata' AND origin_identifier.value = seed.origin_code
JOIN airports origin ON origin.id = origin_identifier.airport_id
JOIN airport_identifiers destination_identifier
  ON destination_identifier.namespace = 'iata' AND destination_identifier.value = seed.destination_code
JOIN airports destination ON destination.id = destination_identifier.airport_id;

INSERT INTO flight_schedules (
    route_id, operating_airline_id, marketing_airline_id, flight_number,
    departure_local_time, arrival_local_time, departure_timezone, arrival_timezone,
    valid_from, valid_to, days_of_week, aircraft_type_code, source_id, confidence
)
SELECT route.id, airline.id, airline.id, seed.flight_number,
       seed.departure_time::time, seed.arrival_time::time,
       origin.timezone, destination.timezone,
       DATE '2026-01-01', DATE '2026-12-31', seed.days_of_week,
       seed.aircraft_type,
       (SELECT id FROM data_sources WHERE provider = 'Sky Road' AND name = 'Initial curated fixture'),
       0.500
FROM (VALUES
    ('KE', 'ICN', 'NRT', '703', '10:00', '12:20', ARRAY[1,2,3,4,5,6,7]::SMALLINT[], 'A321'),
    ('NH', 'NRT', 'ICN', '861', '09:00', '11:40', ARRAY[1,2,3,4,5,6,7]::SMALLINT[], 'B787'),
    ('KE', 'ICN', 'SIN', '643', '23:00', '04:30', ARRAY[1,3,5,7]::SMALLINT[], 'B777'),
    ('SQ', 'SIN', 'ICN', '600', '08:00', '15:30', ARRAY[2,4,6,7]::SMALLINT[], 'A350')
) AS seed(airline_code, origin_code, destination_code, flight_number, departure_time, arrival_time, days_of_week, aircraft_type)
JOIN airline_identifiers airline_identifier
  ON airline_identifier.namespace = 'iata' AND airline_identifier.value = seed.airline_code
JOIN airlines airline ON airline.id = airline_identifier.airline_id
JOIN airport_identifiers origin_identifier
  ON origin_identifier.namespace = 'iata' AND origin_identifier.value = seed.origin_code
JOIN airports origin ON origin.id = origin_identifier.airport_id
JOIN airport_identifiers destination_identifier
  ON destination_identifier.namespace = 'iata' AND destination_identifier.value = seed.destination_code
JOIN airports destination ON destination.id = destination_identifier.airport_id
JOIN routes route
  ON route.origin_airport_id = origin.id AND route.destination_airport_id = destination.id;

INSERT INTO provenance_records (entity_type, entity_id, source_id, source_record_key, evidence_note)
SELECT 'flight_schedule', id,
       (SELECT id FROM data_sources WHERE provider = 'Sky Road' AND name = 'Initial curated fixture'),
       'initial-fixture:' || id::text,
       'Illustrative seed record; not suitable for public factual claims.'
FROM flight_schedules;
