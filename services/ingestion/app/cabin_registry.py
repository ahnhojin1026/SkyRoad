"""Load official airline seat-map configurations without guessing missing values."""

import argparse
import csv
import os
from datetime import date
from pathlib import Path
from typing import Any

import psycopg

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://skyroad:skyroad@localhost:5432/skyroad")


def as_int(value: str, field: str) -> int | None:
    if not value.strip():
        return None
    try:
        parsed = int(value)
    except ValueError as error:
        raise ValueError(f"{field} must be an integer") from error
    if parsed < 0:
        raise ValueError(f"{field} must be non-negative")
    return parsed


def source_id(connection: psycopg.Connection[Any], airline: str, url: str) -> int:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO data_sources (provider, name, source_type, source_url, license_name, notes)
            VALUES (%s, %s, 'official', %s, 'Official airline website',
                    'Official seat-map data; configuration may change and aircraft assignment is not guaranteed.')
            ON CONFLICT (provider, name) DO UPDATE SET source_url = EXCLUDED.source_url
            RETURNING id
            """,
            (airline, f"{airline} official seat map", url),
        )
        return cursor.fetchone()[0]


def load_file(path: Path) -> int:
    loaded = 0
    with psycopg.connect(DATABASE_URL) as connection, path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            airline_code = row["airline_iata"].strip().upper()
            with connection.cursor() as cursor:
                cursor.execute("SELECT airline_id FROM airline_identifiers WHERE namespace='iata' AND value=%s LIMIT 1", (airline_code,))
                airline = cursor.fetchone()
                if airline is None:
                    raise ValueError(f"unknown airline IATA code: {airline_code}")
                cursor.execute(
                    """
                    INSERT INTO aircraft_types (manufacturer, model)
                    VALUES (%s, %s)
                    ON CONFLICT (manufacturer, model) DO UPDATE SET model=EXCLUDED.model
                    RETURNING id
                    """,
                    (row["manufacturer"].strip(), row["model"].strip()),
                )
                aircraft_type = cursor.fetchone()[0]
            url = row["source_url"].strip()
            source = source_id(connection, airline_code, url)
            first = as_int(row.get("first_class_seats", ""), "first_class_seats")
            business = as_int(row.get("business_class_seats", ""), "business_class_seats")
            premium = as_int(row.get("premium_economy_seats", ""), "premium_economy_seats")
            economy = as_int(row.get("economy_class_seats", ""), "economy_class_seats")
            total = as_int(row.get("reported_total_seats", ""), "reported_total_seats")
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO cabin_configurations (
                        airline_id, aircraft_type_id, configuration_code,
                        valid_from, valid_to, first_class_seats, business_class_seats,
                        premium_economy_seats, economy_class_seats, reported_total_seats,
                        source_id, confidence, estimation_status, review_status
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 1.000, 'reported', 'pending')
                    ON CONFLICT (airline_id, aircraft_type_id, configuration_code, valid_from, valid_to)
                    DO UPDATE SET first_class_seats=EXCLUDED.first_class_seats,
                        business_class_seats=EXCLUDED.business_class_seats,
                        premium_economy_seats=EXCLUDED.premium_economy_seats,
                        economy_class_seats=EXCLUDED.economy_class_seats,
                        reported_total_seats=EXCLUDED.reported_total_seats,
                        source_id=EXCLUDED.source_id,
                        review_status='pending', reviewed_by=NULL, reviewed_at=NULL
                    """,
                    (airline[0], aircraft_type, row["configuration_code"].strip(),
                     date.fromisoformat(row["valid_from"]), date.fromisoformat(row["valid_to"]),
                     first, business, premium, economy, total, source),
                )
            loaded += 1
        connection.commit()
    return loaded


def main() -> None:
    parser = argparse.ArgumentParser(description="Load official airline cabin configuration CSV")
    parser.add_argument("csv_path", type=Path)
    args = parser.parse_args()
    print(f"loaded={load_file(args.csv_path)}")


if __name__ == "__main__":
    main()
