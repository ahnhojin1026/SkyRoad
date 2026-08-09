"""Load normalized flight-number schedules into PostgreSQL.

This module performs no network access. The input is a reviewed CSV snapshot
from an official, licensed, or manually curated source.
"""

import argparse
import csv
import os
from contextlib import closing
from pathlib import Path
from typing import Any

import psycopg

from app.scheduled_services import normalize_flight_row


DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://skyroad:skyroad@localhost:5432/skyroad",
)


def source_id(connection: psycopg.Connection[Any]) -> int:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO data_sources (
                provider, name, source_type, license_name, notes
            ) VALUES (
                'Sky Road', 'Reviewed scheduled flight CSV', 'manual',
                'To be replaced with the upstream source license',
                'Input must be reviewed and its upstream provenance recorded before publication.'
            )
            ON CONFLICT (provider, name) DO UPDATE SET notes = EXCLUDED.notes
            RETURNING id
            """
        )
        return cursor.fetchone()[0]


def airline_id(connection: psycopg.Connection[Any], iata_code: str) -> int:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT airline_id FROM airline_identifiers
            WHERE namespace = 'iata' AND value = %s
            ORDER BY valid_from NULLS FIRST, id
            LIMIT 1
            """,
            (iata_code,),
        )
        row = cursor.fetchone()
    if row is None:
        raise ValueError(f"unknown airline IATA code: {iata_code}")
    return row[0]


def endpoint_airport_id(connection: psycopg.Connection[Any], service_id: int, role: str, iata_code: str) -> int:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT endpoint.airport_id
            FROM scheduled_service_endpoints endpoint
            JOIN airport_identifiers identifier
              ON identifier.airport_id = endpoint.airport_id
             AND identifier.namespace = 'iata'
             AND identifier.value = %s
            WHERE endpoint.scheduled_service_id = %s AND endpoint.endpoint_role = %s
            """,
            (iata_code, service_id, role),
        )
        row = cursor.fetchone()
    if row is None:
        raise ValueError(f"flight airport {iata_code} is not a {role} endpoint of scheduled service {service_id}")
    return row[0]


def load_file(path: Path) -> tuple[int, int]:
    loaded = 0
    skipped = 0
    with psycopg.connect(DATABASE_URL) as connection, path.open("r", encoding="utf-8", newline="") as handle:
        source = source_id(connection)
        for raw_row in csv.DictReader(handle):
            row = normalize_flight_row(raw_row)
            operating_id = airline_id(connection, str(row["operating_airline"]))
            with connection.cursor() as cursor:
                if row["scheduled_service_source_record_key"]:
                    cursor.execute(
                        """
                        SELECT ss.id FROM scheduled_services ss
                        JOIN data_sources ds ON ds.id = ss.source_id
                        WHERE ss.source_record_key = %s
                          AND ds.provider = 'Sky Road'
                          AND ds.name = 'Reviewed scheduled service CSV'
                        """,
                        (row["scheduled_service_source_record_key"],),
                    )
                    service_row = cursor.fetchone()
                    if service_row is None:
                        raise ValueError(f"unknown scheduled service source key: {row['scheduled_service_source_record_key']}")
                    service_id = service_row[0]
                else:
                    cursor.execute("SELECT id FROM scheduled_services WHERE id = %s", (row["scheduled_service_id"],))
                    service_row = cursor.fetchone()
                    if service_row is None:
                        raise ValueError(f"unknown scheduled_service_id: {row['scheduled_service_id']}")
                    service_id = service_row[0]
                cursor.execute(
                    """
                    INSERT INTO scheduled_flights (
                        scheduled_service_id, operating_airline_id,
                        operating_flight_number, departure_local_time,
                        arrival_local_time, departure_timezone, arrival_timezone,
                        days_of_week, valid_from, valid_to, aircraft_type_code,
                        source_id, source_record_key, confidence, estimation_status
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 0.700, 'reported')
                    ON CONFLICT (source_id, source_record_key) WHERE source_id IS NOT NULL AND source_record_key IS NOT NULL
                    DO UPDATE SET
                        scheduled_service_id = EXCLUDED.scheduled_service_id,
                        operating_airline_id = EXCLUDED.operating_airline_id,
                        operating_flight_number = EXCLUDED.operating_flight_number,
                        departure_local_time = EXCLUDED.departure_local_time,
                        arrival_local_time = EXCLUDED.arrival_local_time,
                        departure_timezone = EXCLUDED.departure_timezone,
                        arrival_timezone = EXCLUDED.arrival_timezone,
                        days_of_week = EXCLUDED.days_of_week,
                        valid_from = EXCLUDED.valid_from,
                        valid_to = EXCLUDED.valid_to,
                        aircraft_type_code = EXCLUDED.aircraft_type_code
                    RETURNING id
                    """,
                    (
                        service_id, operating_id,
                        row["operating_flight_number"], row["departure_local_time"],
                        row["arrival_local_time"], row["departure_timezone"],
                        row["arrival_timezone"], row["days_of_week"],
                        row["valid_from"], row["valid_to"], row["aircraft_type_code"],
                        source, row["source_record_key"],
                    ),
                )
                flight_id = cursor.fetchone()[0]
                origin_endpoint = endpoint_airport_id(connection, service_id, "origin", str(row["origin_iata"]))
                destination_endpoint = endpoint_airport_id(connection, service_id, "destination", str(row["destination_iata"]))
                cursor.execute("DELETE FROM scheduled_flight_endpoints WHERE scheduled_flight_id=%s", (flight_id,))
                cursor.executemany(
                    "INSERT INTO scheduled_flight_endpoints (scheduled_flight_id, scheduled_service_id, endpoint_role, airport_id, source_id) VALUES (%s, %s, %s, %s, %s)",
                    [
                        (flight_id, service_id, "origin", origin_endpoint, source),
                        (flight_id, service_id, "destination", destination_endpoint, source),
                    ],
                )
                cursor.execute("DELETE FROM scheduled_flight_marketing WHERE scheduled_flight_id = %s", (flight_id,))
                for marketing in row["marketing"]:
                    marketing_id = airline_id(connection, str(marketing["airline"]))
                    cursor.execute(
                        """
                        INSERT INTO scheduled_flight_marketing (
                            scheduled_flight_id, marketing_airline_id,
                            marketing_flight_number, source_id
                        ) VALUES (%s, %s, %s, %s)
                        ON CONFLICT DO NOTHING
                        """,
                        (flight_id, marketing_id, marketing["flight_number"], source),
                    )
            loaded += 1
        connection.commit()
    return loaded, skipped


def main() -> None:
    parser = argparse.ArgumentParser(description="Load reviewed scheduled flight CSV")
    parser.add_argument("csv_path", type=Path)
    args = parser.parse_args()
    loaded, skipped = load_file(args.csv_path)
    print(f"loaded={loaded} skipped={skipped}")


if __name__ == "__main__":
    main()
