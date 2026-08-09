-- Stable source keys make scheduled-flight imports idempotent across reruns.

ALTER TABLE scheduled_flights
    ADD COLUMN IF NOT EXISTS source_record_key TEXT;

CREATE UNIQUE INDEX IF NOT EXISTS scheduled_flights_source_key_idx
    ON scheduled_flights (source_id, source_record_key)
    WHERE source_id IS NOT NULL AND source_record_key IS NOT NULL;
