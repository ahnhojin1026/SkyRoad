ALTER TABLE scheduled_services
    ADD COLUMN IF NOT EXISTS source_record_key TEXT;

CREATE UNIQUE INDEX IF NOT EXISTS scheduled_services_source_key_idx
    ON scheduled_services (source_id, source_record_key)
    WHERE source_id IS NOT NULL AND source_record_key IS NOT NULL;
