-- Curated development registry. This is not an official complete code list.
-- Verify each record against licensed IATA/ICAO or primary airline sources before publication.

INSERT INTO data_sources (
    provider, name, source_type, license_name, notes
) VALUES (
    'Sky Road', 'Curated Asian airline registry', 'manual', 'Internal development fixture',
    'Hand-curated starter registry; every record requires verification before public claims.'
)
ON CONFLICT (provider, name) DO NOTHING;

INSERT INTO airlines (legal_name, commercial_name, country_code)
VALUES
    ('Asiana Airlines, Inc.', 'Asiana Airlines', 'KR'),
    ('Japan Airlines Co., Ltd.', 'Japan Airlines', 'JP'),
    ('Cathay Pacific Airways Limited', 'Cathay Pacific', 'HK'),
    ('China Eastern Airlines Corporation Limited', 'China Eastern', 'CN'),
    ('China Southern Airlines Company Limited', 'China Southern', 'CN'),
    ('EVA Airways Corporation', 'EVA Air', 'TW'),
    ('Thai Airways International Public Company Limited', 'Thai Airways', 'TH'),
    ('Vietnam Airlines JSC', 'Vietnam Airlines', 'VN'),
    ('Air India Limited', 'Air India', 'IN'),
    ('Malaysia Airlines Berhad', 'Malaysia Airlines', 'MY')
ON CONFLICT (legal_name, commercial_name) DO NOTHING;

INSERT INTO airline_identifiers (airline_id, namespace, value, source_id, confidence)
SELECT a.id, codes.namespace, codes.value,
       (SELECT id FROM data_sources WHERE provider = 'Sky Road' AND name = 'Curated Asian airline registry'),
       0.700
FROM airlines a
JOIN (VALUES
    ('Asiana Airlines', 'iata', 'OZ'), ('Asiana Airlines', 'icao', 'AAR'),
    ('Japan Airlines', 'iata', 'JL'), ('Japan Airlines', 'icao', 'JAL'),
    ('Cathay Pacific', 'iata', 'CX'), ('Cathay Pacific', 'icao', 'CPA'),
    ('China Eastern', 'iata', 'MU'), ('China Eastern', 'icao', 'CES'),
    ('China Southern', 'iata', 'CZ'), ('China Southern', 'icao', 'CSN'),
    ('EVA Air', 'iata', 'BR'), ('EVA Air', 'icao', 'EVA'),
    ('Thai Airways', 'iata', 'TG'), ('Thai Airways', 'icao', 'THA'),
    ('Vietnam Airlines', 'iata', 'VN'), ('Vietnam Airlines', 'icao', 'HVN'),
    ('Air India', 'iata', 'AI'), ('Air India', 'icao', 'AIC'),
    ('Malaysia Airlines', 'iata', 'MH'), ('Malaysia Airlines', 'icao', 'MAS')
) AS codes(commercial_name, namespace, value)
  ON a.commercial_name = codes.commercial_name
WHERE NOT EXISTS (
    SELECT 1 FROM airline_identifiers existing
    WHERE existing.namespace = codes.namespace AND existing.value = codes.value
);

INSERT INTO airline_aliases (
    airline_id, alias, alias_type, language_code, normalized_value, source_id, confidence
)
SELECT a.id, aliases.alias, aliases.alias_type, aliases.language_code,
       aliases.normalized_value,
       (SELECT id FROM data_sources WHERE provider = 'Sky Road' AND name = 'Curated Asian airline registry'),
       0.700
FROM airlines a
JOIN (VALUES
    ('Korean Air', 'KAL', 'short_name', 'en', 'kal'),
    ('ANA', 'All Nippon Airways', 'legal', 'en', 'all nippon airways'),
    ('Singapore Airlines', 'SIA', 'short_name', 'en', 'sia'),
    ('Asiana Airlines', '아시아나항공', 'translated', 'ko', '아시아나항공'),
    ('Japan Airlines', 'JAL', 'short_name', 'en', 'jal'),
    ('Cathay Pacific', 'Cathay', 'short_name', 'en', 'cathay'),
    ('EVA Air', '長榮航空', 'translated', 'zh', '長榮航空'),
    ('Vietnam Airlines', 'Vietnam Airlines JSC', 'legal', 'en', 'vietnam airlines jsc'),
    ('Malaysia Airlines', 'MAS', 'short_name', 'en', 'mas')
) AS aliases(commercial_name, alias, alias_type, language_code, normalized_value)
  ON a.commercial_name = aliases.commercial_name
WHERE NOT EXISTS (
    SELECT 1 FROM airline_aliases existing
    WHERE existing.airline_id = a.id
      AND existing.normalized_value = aliases.normalized_value
      AND existing.alias_type = aliases.alias_type
);

INSERT INTO airline_identity_reviews (
    candidate_name, candidate_identifier_namespace, candidate_identifier_value,
    status, reason, evidence_source_id
)
VALUES
    ('Korean Air', 'callsign', 'KAL', 'pending', 'Callsign/brand relationship requires source verification.',
     (SELECT id FROM data_sources WHERE provider = 'Sky Road' AND name = 'Curated Asian airline registry')),
    ('Air India Express', 'iata', 'IX', 'pending', 'Separate operating entity or brand relationship requires review.',
     (SELECT id FROM data_sources WHERE provider = 'Sky Road' AND name = 'Curated Asian airline registry')),
    ('ZIPAIR', 'iata', 'ZG', 'pending', 'Subsidiary/brand relationship requires review.',
     (SELECT id FROM data_sources WHERE provider = 'Sky Road' AND name = 'Curated Asian airline registry'));
