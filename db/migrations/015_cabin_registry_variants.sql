ALTER TABLE cabin_configurations
    ADD COLUMN IF NOT EXISTS configuration_code TEXT,
    ADD COLUMN IF NOT EXISTS reported_total_seats SMALLINT CHECK (reported_total_seats IS NULL OR reported_total_seats >= 0);

ALTER TABLE cabin_configurations
    ALTER COLUMN first_class_seats DROP NOT NULL,
    ALTER COLUMN business_class_seats DROP NOT NULL,
    ALTER COLUMN premium_economy_seats DROP NOT NULL,
    ALTER COLUMN economy_class_seats DROP NOT NULL;

ALTER TABLE cabin_configurations DROP CONSTRAINT IF EXISTS cabin_configurations_total_seats_check;
ALTER TABLE cabin_configurations DROP COLUMN total_seats;
ALTER TABLE cabin_configurations ADD COLUMN total_seats SMALLINT GENERATED ALWAYS AS (
    CASE
        WHEN first_class_seats IS NOT NULL
         AND business_class_seats IS NOT NULL
         AND premium_economy_seats IS NOT NULL
         AND economy_class_seats IS NOT NULL
            THEN first_class_seats + business_class_seats + premium_economy_seats + economy_class_seats
        ELSE reported_total_seats
    END
) STORED;

ALTER TABLE cabin_configurations DROP CONSTRAINT IF EXISTS cabin_configurations_airline_id_aircraft_type_id_valid_from_valid_to_key;
CREATE UNIQUE INDEX IF NOT EXISTS cabin_configurations_variant_idx
    ON cabin_configurations (airline_id, aircraft_type_id, configuration_code, valid_from, valid_to);
