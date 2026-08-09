"""Offline loader for a reviewed airline identity registry CSV."""

import argparse
import csv
import os
from pathlib import Path
from typing import Any

import psycopg

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://skyroad:skyroad@localhost:5432/skyroad")


def source_id(connection: psycopg.Connection[Any]) -> int:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO data_sources (provider, name, source_type, license_name, notes)
            VALUES ('Sky Road', 'Reviewed airline registry CSV', 'manual',
                    'To be replaced with the upstream source license',
                    'Reviewed identity registry; verify against official or licensed sources.')
            ON CONFLICT (provider, name) DO UPDATE SET notes = EXCLUDED.notes
            RETURNING id
            """
        )
        return cursor.fetchone()[0]


def load_file(path: Path) -> int:
    loaded = 0
    with psycopg.connect(DATABASE_URL) as connection, path.open(encoding="utf-8", newline="") as handle:
        source = source_id(connection)
        for row in csv.DictReader(handle):
            legal_name = row["legal_name"].strip()
            commercial_name = row["commercial_name"].strip()
            if not legal_name or not commercial_name:
                raise ValueError("legal_name and commercial_name are required")
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO airlines (legal_name, commercial_name, country_code, status)
                    VALUES (%s, %s, %s, 'active')
                    ON CONFLICT (legal_name, commercial_name) DO UPDATE
                    SET country_code = COALESCE(EXCLUDED.country_code, airlines.country_code)
                    RETURNING id
                    """,
                    (legal_name, commercial_name, row.get("country_code", "").strip().upper() or None),
                )
                airline = cursor.fetchone()[0]
                for namespace in ("iata", "icao", "callsign"):
                    value = row.get(namespace, "").strip().upper()
                    if not value:
                        continue
                    cursor.execute(
                        """
                        INSERT INTO airline_identifiers (airline_id, namespace, value, source_id, confidence)
                        VALUES (%s, %s, %s, %s, 0.900)
                        ON CONFLICT (namespace, value, valid_from) DO UPDATE
                        SET airline_id = EXCLUDED.airline_id, source_id = EXCLUDED.source_id,
                            confidence = EXCLUDED.confidence
                        """,
                        (airline, namespace, value, source),
                    )
                alias = row.get("alias", "").strip()
                if alias:
                    cursor.execute(
                        """
                        INSERT INTO airline_aliases (
                            airline_id, alias, alias_type, language_code,
                            normalized_value, source_id, confidence
                        ) VALUES (%s, %s, 'short_name', %s, %s, %s, 0.900)
                        ON CONFLICT (airline_id, normalized_value, alias_type) DO UPDATE
                        SET source_id = EXCLUDED.source_id, confidence = EXCLUDED.confidence
                        """,
                        (airline, alias, row.get("language_code", "").strip() or None,
                         alias.casefold(), source),
                    )
            loaded += 1
        connection.commit()
    return loaded


def main() -> None:
    parser = argparse.ArgumentParser(description="Load reviewed airline registry CSV")
    parser.add_argument("csv_path", type=Path)
    args = parser.parse_args()
    print(f"loaded={load_file(args.csv_path)}")


if __name__ == "__main__":
    main()
