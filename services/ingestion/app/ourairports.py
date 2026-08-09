import csv
import hashlib
import os
import shutil
import tempfile
from contextlib import closing
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from urllib.request import urlopen

import psycopg
from psycopg import sql
from timezonefinder import TimezoneFinder


SOURCE_URL = "https://davidmegginson.github.io/ourairports-data/airports.csv"
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://skyroad:skyroad@localhost:5432/skyroad",
)
RAW_DATA_DIR = Path(os.getenv("RAW_DATA_DIR", "data/raw"))
MIN_LATITUDE = -90.0
MAX_LATITUDE = 90.0
MIN_LONGITUDE = -180.0
MAX_LONGITUDE = 180.0


def download_snapshot() -> tuple[Path, str, int]:
    RAW_DATA_DIR.mkdir(parents=True, exist_ok=True)
    run_stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    target = RAW_DATA_DIR / f"ourairports-airports-{run_stamp}.csv"
    digest = hashlib.sha256()
    byte_count = 0

    with tempfile.NamedTemporaryFile(dir=RAW_DATA_DIR, delete=False) as temporary:
        temporary_path = Path(temporary.name)
        try:
            with urlopen(SOURCE_URL, timeout=60) as response:
                while chunk := response.read(1024 * 1024):
                    temporary.write(chunk)
                    digest.update(chunk)
                    byte_count += len(chunk)
            temporary.flush()
            os.fsync(temporary.fileno())
            shutil.move(temporary_path, target)
        except Exception:
            temporary_path.unlink(missing_ok=True)
            raise

    return target, digest.hexdigest(), byte_count


def parse_float(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return float(value)
    except ValueError:
        return None


def normalize_airport_type(value: str) -> str:
    return {
        "large_airport": "airport",
        "medium_airport": "airport",
        "small_airport": "airport",
        "closed_airport": "closed",
        "seaplane_base": "seaplane_base",
        "heliport": "heliport",
    }.get(value, "unknown")


def valid_coordinates(latitude: float | None, longitude: float | None) -> bool:
    return (
        latitude is not None
        and longitude is not None
        and MIN_LATITUDE <= latitude <= MAX_LATITUDE
        and MIN_LONGITUDE <= longitude <= MAX_LONGITUDE
    )


def airport_rows(snapshot: Path) -> list[dict[str, str]]:
    with snapshot.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def source_id(connection: psycopg.Connection[Any]) -> int:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO data_sources (
                provider, name, source_type, source_url, license_name,
                attribution_text, redistribution_allowed, commercial_use_allowed,
                derivative_data_allowed, notes
            ) VALUES (
                'OurAirports', 'airports.csv', 'open_dataset', %s, 'Public Domain',
                'Data from OurAirports', TRUE, TRUE, TRUE,
                'Updated daily; source records are preserved as raw snapshots.'
            )
            ON CONFLICT (provider, name) DO UPDATE SET
                source_url = EXCLUDED.source_url,
                license_name = EXCLUDED.license_name,
                attribution_text = EXCLUDED.attribution_text,
                notes = EXCLUDED.notes
            RETURNING id
            """,
            (SOURCE_URL,),
        )
        return cursor.fetchone()[0]


def upsert_identifier(
    connection: psycopg.Connection[Any],
    airport_id: int,
    namespace: str,
    value: str,
    source: int,
) -> None:
    if not value:
        return
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT id FROM airport_identifiers
            WHERE namespace = %s AND value = %s
            ORDER BY valid_from NULLS FIRST, id
            LIMIT 1
            """,
            (namespace, value),
        )
        existing = cursor.fetchone()
        if existing:
            cursor.execute(
                """
                UPDATE airport_identifiers
                SET airport_id = %s, source_id = %s, confidence = 1.000
                WHERE id = %s
                """,
                (airport_id, source, existing[0]),
            )
        else:
            cursor.execute(
                """
                INSERT INTO airport_identifiers (
                    airport_id, namespace, value, source_id, confidence
                ) VALUES (%s, %s, %s, %s, 1.000)
                """,
                (airport_id, namespace, value, source),
            )


def find_existing_airport(
    connection: psycopg.Connection[Any],
    iata_code: str,
    icao_code: str,
    external_ident: str,
) -> int | None:
    identifiers = [("iata", iata_code), ("icao", icao_code), ("other", f"ourairports:{external_ident}")]
    with connection.cursor() as cursor:
        for namespace, value in identifiers:
            if not value:
                continue
            cursor.execute(
                """
                SELECT airport_id FROM airport_identifiers
                WHERE namespace = %s AND value = %s
                ORDER BY valid_from NULLS FIRST, id
                LIMIT 1
                """,
                (namespace, value),
            )
            match = cursor.fetchone()
            if match:
                return match[0]
    return None


def upsert_airport(
    connection: psycopg.Connection[Any],
    row: dict[str, str],
    source: int,
    raw_snapshot_uri: str,
    timezone_finder: TimezoneFinder,
) -> tuple[bool, bool]:
    latitude = parse_float(row.get("latitude_deg"))
    longitude = parse_float(row.get("longitude_deg"))
    if not valid_coordinates(latitude, longitude):
        return False, False

    external_ident = row.get("ident", "").strip()
    if not external_ident or not row.get("name", "").strip():
        return False, False

    iata_code = row.get("iata_code", "").strip().upper()
    icao_code = row.get("icao_code", "").strip().upper()
    local_code = row.get("local_code", "").strip().upper()
    timezone_name = timezone_finder.timezone_at(lat=latitude, lng=longitude) or "Etc/UTC"
    elevation_ft = parse_float(row.get("elevation_ft"))
    elevation_m = round(elevation_ft * 0.3048) if elevation_ft is not None else None
    airport_type = normalize_airport_type(row.get("type", ""))
    existing_id = find_existing_airport(connection, iata_code, icao_code, external_ident)

    with connection.cursor() as cursor:
        if existing_id is None:
            cursor.execute(
                """
                INSERT INTO airports (
                    name, city_name, country_code, timezone, location,
                    elevation_m, airport_type
                ) VALUES (
                    %s, %s, %s, %s,
                    ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography,
                    %s, %s
                )
                RETURNING id
                """,
                (
                    row["name"].strip(),
                    row.get("municipality", "").strip() or None,
                    row.get("iso_country", "").strip().upper() or None,
                    timezone_name,
                    longitude,
                    latitude,
                    elevation_m,
                    airport_type,
                ),
            )
            airport_id = cursor.fetchone()[0]
            created = True
        else:
            cursor.execute(
                """
                UPDATE airports SET
                    name = %s,
                    city_name = %s,
                    country_code = %s,
                    timezone = %s,
                    location = ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography,
                    elevation_m = %s,
                    airport_type = %s
                WHERE id = %s
                """,
                (
                    row["name"].strip(),
                    row.get("municipality", "").strip() or None,
                    row.get("iso_country", "").strip().upper() or None,
                    timezone_name,
                    longitude,
                    latitude,
                    elevation_m,
                    airport_type,
                    existing_id,
                ),
            )
            airport_id = existing_id
            created = False

    upsert_identifier(connection, airport_id, "other", f"ourairports:{external_ident}", source)
    upsert_identifier(connection, airport_id, "iata", iata_code, source)
    upsert_identifier(connection, airport_id, "icao", icao_code, source)
    upsert_identifier(connection, airport_id, "local", local_code, source)

    with connection.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO provenance_records (
                entity_type, entity_id, source_id, source_record_key,
                raw_snapshot_uri, source_observed_at, transformation_version,
                evidence_note
            ) VALUES (
                'airport', %s, %s, %s, %s, now(), 'ourairports-v1', %s
            )
            """,
            (
                airport_id,
                source,
                external_ident,
                raw_snapshot_uri,
                "Timezone derived from coordinates using timezonefinder; source does not provide an IANA timezone.",
            ),
        )
    return created, True


def run() -> None:
    snapshot, checksum, byte_count = download_snapshot()
    rows = airport_rows(snapshot)
    finder = TimezoneFinder()
    run_started_at = datetime.now(timezone.utc)
    imported = 0
    created = 0
    skipped = 0

    with closing(psycopg.connect(DATABASE_URL)) as connection:
        connection.autocommit = False
        source = source_id(connection)
        with connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO ingestion_runs (
                    source_id, started_at, status, input_uri, checksum, byte_count
                ) VALUES (%s, %s, 'running', %s, %s, %s)
                RETURNING id
                """,
                (source, run_started_at, SOURCE_URL, checksum, byte_count),
            )
            run_id = cursor.fetchone()[0]

        try:
            for row in rows:
                if row.get("type") not in {
                    "large_airport",
                    "medium_airport",
                    "small_airport",
                    "closed_airport",
                    "seaplane_base",
                    "heliport",
                }:
                    skipped += 1
                    continue
                did_create, did_import = upsert_airport(
                    connection,
                    row,
                    source,
                    str(snapshot),
                    finder,
                )
                created += int(did_create)
                imported += int(did_import)

            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    UPDATE ingestion_runs
                    SET completed_at = now(), status = 'completed',
                        record_count = %s, imported_count = %s, skipped_count = %s
                    WHERE id = %s
                    """,
                    (len(rows), imported, skipped, run_id),
                )
            connection.commit()
        except Exception as error:
            connection.rollback()
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    UPDATE ingestion_runs
                    SET completed_at = now(), status = 'failed', error_message = %s
                    WHERE id = %s
                    """,
                    (str(error), run_id),
                )
            connection.commit()
            raise

    print(
        f"Imported OurAirports snapshot: rows={len(rows)} imported={imported} "
        f"created={created} skipped={skipped} sha256={checksum}"
    )


if __name__ == "__main__":
    run()
