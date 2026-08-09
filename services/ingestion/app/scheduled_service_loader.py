"""Offline loader for aggregate scheduled services."""

import argparse
import csv
import os
from pathlib import Path
from typing import Any

import psycopg

from app.scheduled_services import normalize_service_row

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://skyroad:skyroad@localhost:5432/skyroad")


def source_id(connection: psycopg.Connection[Any]) -> int:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO data_sources (provider, name, source_type, license_name, notes)
            VALUES ('Sky Road', 'Reviewed scheduled service CSV', 'manual',
                    'To be replaced with the upstream source license',
                    'Aggregate schedule input; carrier frequencies are not inferred.')
            ON CONFLICT (provider, name) DO UPDATE SET notes = EXCLUDED.notes
            RETURNING id
            """
        )
        return cursor.fetchone()[0]


def airline_ids(connection: psycopg.Connection[Any], codes: list[str]) -> list[int]:
    result = []
    for code in codes:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT airline_id FROM airline_identifiers WHERE namespace='iata' AND value=%s LIMIT 1",
                (code,),
            )
            row = cursor.fetchone()
        if row is None:
            raise ValueError(f"unknown airline IATA code: {code}")
        result.append(row[0])
    return result


def location_group(connection: psycopg.Connection[Any], name: str, country: str | None, source: int) -> int:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO location_groups (group_type, name, country_code, source_id)
            VALUES ('city', %s, %s, %s)
            ON CONFLICT (group_type, name, country_code) DO UPDATE SET source_id = EXCLUDED.source_id
            RETURNING id
            """,
            (name, country, source),
        )
        return cursor.fetchone()[0]


def airport_id(connection: psycopg.Connection[Any], code: str) -> int:
    with connection.cursor() as cursor:
        cursor.execute("SELECT airport_id FROM airport_identifiers WHERE namespace='iata' AND value=%s LIMIT 1", (code,))
        row = cursor.fetchone()
    if row is None:
        raise ValueError(f"unknown airport IATA code: {code}")
    return row[0]


def load_file(path: Path) -> int:
    loaded = 0
    with psycopg.connect(DATABASE_URL) as connection, path.open(encoding="utf-8", newline="") as handle:
        source = source_id(connection)
        for raw in csv.DictReader(handle):
            row = normalize_service_row(raw)
            key = row["source_record_key"] or f"{row['origin']}:{row['destination']}:{row['valid_from']}"
            origin = location_group(connection, str(row["origin"]), row["origin_country"], source)
            destination = location_group(connection, str(row["destination"]), row["destination_country"], source)
            carriers = airline_ids(connection, list(row["airlines"]))
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO scheduled_services (
                        origin_location_group_id, destination_location_group_id,
                        frequency, frequency_unit, is_direct, valid_from, valid_to,
                        season, launch_note, source_id, source_record_key,
                        confidence, estimation_status
                    ) VALUES (%s, %s, %s, 'per_week', %s, %s, %s, %s, %s, %s, %s, 0.600, 'reported')
                    ON CONFLICT (source_id, source_record_key) WHERE source_id IS NOT NULL AND source_record_key IS NOT NULL
                    DO UPDATE SET frequency=EXCLUDED.frequency, is_direct=EXCLUDED.is_direct,
                                  valid_from=EXCLUDED.valid_from, valid_to=EXCLUDED.valid_to,
                                  season=EXCLUDED.season, launch_note=EXCLUDED.launch_note
                    RETURNING id
                    """,
                    (origin, destination, row["frequency_per_week"], row["is_direct"],
                     row["valid_from"], row["valid_to"], row["season"], row["launch_note"], source, key),
                )
                service = cursor.fetchone()[0]
                origin_airports = row["origin_airports"] or row["airport_variants"]
                destination_airports = row["destination_airports"]
                cursor.execute("DELETE FROM scheduled_service_endpoints WHERE scheduled_service_id=%s", (service,))
                for role, codes in (("origin", origin_airports), ("destination", destination_airports)):
                    for code in codes:
                        cursor.execute(
                            """
                            INSERT INTO scheduled_service_endpoints (scheduled_service_id, endpoint_role, airport_id, source_id)
                            VALUES (%s, %s, %s, %s)
                            ON CONFLICT (scheduled_service_id, endpoint_role, airport_id) DO UPDATE SET source_id = EXCLUDED.source_id
                            """,
                            (service, role, airport_id(connection, code), source),
                        )
                for code in origin_airports:
                    cursor.execute(
                        """
                        INSERT INTO location_group_members (location_group_id, airport_id, source_id)
                        VALUES (%s, %s, %s)
                        ON CONFLICT (location_group_id, airport_id) DO UPDATE SET source_id = EXCLUDED.source_id
                        """,
                        (origin, airport_id(connection, code), source),
                    )
                cursor.execute("DELETE FROM scheduled_service_airlines WHERE scheduled_service_id=%s", (service,))
                for airline in carriers:
                    cursor.execute(
                        "INSERT INTO scheduled_service_airlines (scheduled_service_id, airline_id, role, source_id, confidence) VALUES (%s, %s, 'participating', %s, 0.600)",
                        (service, airline, source),
                    )
                cursor.execute("DELETE FROM scheduled_service_stops WHERE scheduled_service_id=%s", (service,))
                for sequence, code in enumerate(row["via"], start=1):
                    cursor.execute(
                        "INSERT INTO scheduled_service_stops (scheduled_service_id, stop_sequence, airport_id, source_id) VALUES (%s, %s, %s, %s)",
                        (service, sequence, airport_id(connection, code), source),
                    )
            loaded += 1
        connection.commit()
    return loaded


def main() -> None:
    parser = argparse.ArgumentParser(description="Load reviewed scheduled service CSV")
    parser.add_argument("csv_path", type=Path)
    args = parser.parse_args()
    print(f"loaded={load_file(args.csv_path)}")


if __name__ == "__main__":
    main()
