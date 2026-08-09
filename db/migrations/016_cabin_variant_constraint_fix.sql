ALTER TABLE cabin_configurations
    DROP CONSTRAINT IF EXISTS cabin_configurations_airline_id_aircraft_type_id_valid_from_key,
    DROP CONSTRAINT IF EXISTS cabin_configurations_airline_id_aircraft_type_id_valid_from_valid_to_key;

CREATE UNIQUE INDEX IF NOT EXISTS cabin_configurations_variant_idx_v2
    ON cabin_configurations (airline_id, aircraft_type_id, configuration_code, valid_from, valid_to);
