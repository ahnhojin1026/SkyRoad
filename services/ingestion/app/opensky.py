import argparse
import json
import os
import hashlib
import re
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import psycopg


API_BASE_URL = "https://opensky-network.org/api"
AUTH_URL = "https://auth.opensky-network.org/auth/realms/opensky-network/protocol/openid-connect/token"
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://skyroad:skyroad@localhost:5432/skyroad",
)
RAW_DATA_DIR = Path(os.getenv("RAW_DATA_DIR", "data/raw"))


def unix_seconds(value: datetime) -> int:
    return int(value.timestamp())


def as_utc(value: int | None) -> datetime | None:
    if value is None:
        return None
    return datetime.fromtimestamp(value, tz=timezone.utc)


def get_token() -> str | None:
    client_id = os.getenv("OPENSKY_CLIENT_ID")
    client_secret = os.getenv("OPENSKY_CLIENT_SECRET")
    if not client_id or not client_secret:
        return None

    body = urlencode({
        "grant_type": "client_credentials",
        "client_id": client_id,
        "client_secret": client_secret,
    }).encode()
    request = Request(AUTH_URL, data=body, method="POST", headers={
        "Content-Type": "application/x-www-form-urlencoded",
    })
    with urlopen(request, timeout=30) as response:
        return json.load(response)["access_token"]


def fetch_endpoint(path: str, params: dict[str, int | str]) -> dict[str, Any]:
    token = os.getenv("OPENSKY_ACCESS_TOKEN") or get_token()
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = Request(
        f"{API_BASE_URL}{path}?{urlencode(params)}",
        headers=headers,
    )
    with urlopen(request, timeout=60) as response:
        return json.load(response)


def load_or_fetch(args: argparse.Namespace) -> tuple[dict[str, Any], Path]:
    RAW_DATA_DIR.mkdir(parents=True, exist_ok=True)
    run_stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    target = RAW_DATA_DIR / f"opensky-{args.airport}-{args.begin:%Y%m%d}-{run_stamp}.json"

    if args.fixture:
        fixture_path = Path(args.fixture)
        payload = json.loads(fixture_path.read_text(encoding="utf-8"))
    else:
        if os.getenv("OPENSKY_LICENSE_APPROVED", "false").lower() != "true":
            raise RuntimeError(
                "OpenSky network access is disabled. Set OPENSKY_LICENSE_APPROVED=true "
                "only after obtaining the required written permission/license."
            )
        if args.end - args.begin > timedelta(days=2):
            raise ValueError("OpenSky aircraft/airport request windows must be at most 2 days.")
        payload = {
            "arrivals": fetch_endpoint("/flights/arrival", {
                "airport": args.airport,
                "begin": unix_seconds(args.begin),
                "end": unix_seconds(args.end),
            }),
            "departures": fetch_endpoint("/flights/departure", {
                "airport": args.airport,
                "begin": unix_seconds(args.begin),
                "end": unix_seconds(args.end),
            }),
        }

    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    target.write_bytes(raw)
    return payload, target


def source_id(connection: psycopg.Connection[Any]) -> int:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO data_sources (
                provider, name, source_type, source_url, license_name,
                attribution_text, redistribution_allowed, commercial_use_allowed,
                derivative_data_allowed, notes
            ) VALUES (
                'OpenSky Network', 'Flight operations API', 'observed', %s,
                'OpenSky Terms and Data License Agreement', 'Data from OpenSky Network',
                NULL, NULL, NULL,
                'Written permission/license required before operational API use.'
            )
            ON CONFLICT (provider, name) DO UPDATE SET
                source_url = EXCLUDED.source_url,
                license_name = EXCLUDED.license_name,
                attribution_text = EXCLUDED.attribution_text,
                notes = EXCLUDED.notes
            RETURNING id
            """,
            (API_BASE_URL,),
        )
        return cursor.fetchone()[0]


def find_airport_id(connection: psycopg.Connection[Any], icao_code: str | None) -> int | None:
    if not icao_code:
        return None
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT airport_id FROM airport_identifiers
            WHERE namespace = 'icao' AND value = %s
            ORDER BY valid_from NULLS FIRST, id
            LIMIT 1
            """,
            (icao_code.upper(),),
        )
        row = cursor.fetchone()
        return row[0] if row else None


def upsert_aircraft(connection: psycopg.Connection[Any], icao24: str, source: int) -> int:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO aircraft (icao24, source_id)
            VALUES (%s, %s)
            ON CONFLICT (icao24) DO UPDATE SET source_id = EXCLUDED.source_id
            RETURNING id
            """,
            (icao24.lower(), source),
        )
        return cursor.fetchone()[0]


def record_callsign_candidate(
    connection: psycopg.Connection[Any],
    operation_id: int,
    callsign: str | None,
) -> None:
    if not callsign:
        return
    prefix = callsign_icao_prefix(callsign)
    if prefix is None:
        return

    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT airline_id FROM airline_identifiers
            WHERE namespace = 'icao' AND value = %s
            """,
            (prefix,),
        )
        matches = cursor.fetchall()
        if len(matches) != 1:
            return
        airline_id = matches[0][0]
        cursor.execute(
            """
            INSERT INTO airline_match_candidates (
                operation_id, airline_id, match_method, observed_value,
                confidence, evidence
            ) VALUES (%s, %s, 'callsign_icao_prefix', %s, 0.950, %s::jsonb)
            ON CONFLICT (operation_id, airline_id, match_method) DO UPDATE SET
                observed_value = EXCLUDED.observed_value,
                confidence = EXCLUDED.confidence,
                evidence = EXCLUDED.evidence,
                status = CASE
                    WHEN airline_match_candidates.status = 'accepted'
                    THEN airline_match_candidates.status
                    ELSE 'proposed'
                END
            """,
            (
                operation_id,
                airline_id,
                prefix,
                json.dumps({"rule": "first three alphabetic callsign characters"}),
            ),
        )


def callsign_icao_prefix(callsign: str | None) -> str | None:
    if not callsign:
        return None
    normalized = re.sub(r"[^A-Z0-9]", "", callsign.upper())
    prefix = normalized[:3]
    if len(prefix) != 3 or not prefix.isalpha():
        return None
    return prefix


def upsert_operation(
    connection: psycopg.Connection[Any],
    record: dict[str, Any],
    direction: str,
    airport: str,
    source: int,
    raw_snapshot_uri: str,
) -> bool:
    icao24 = str(record.get("icao24") or "").lower()
    first_seen = as_utc(record.get("firstSeen"))
    last_seen = as_utc(record.get("lastSeen"))
    if not icao24 or first_seen is None:
        return False

    origin_code = record.get("estDepartureAirport")
    destination_code = record.get("estArrivalAirport")
    if direction == "arrival" and not destination_code:
        destination_code = airport
    if direction == "departure" and not origin_code:
        origin_code = airport
    origin_id = find_airport_id(connection, origin_code)
    destination_id = find_airport_id(connection, destination_code)
    aircraft_id = upsert_aircraft(connection, icao24, source)
    route_id = None

    if origin_id and destination_id and origin_id != destination_id:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT id FROM routes
                WHERE origin_airport_id = %s AND destination_airport_id = %s
                """,
                (origin_id, destination_id),
            )
            route = cursor.fetchone()
            route_id = route[0] if route else None

    source_record_key = f"{direction}:{icao24}:{record.get('firstSeen')}"
    actual_departure = first_seen if direction == "departure" else None
    actual_arrival = last_seen if direction == "arrival" else None

    with connection.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO flight_operations (
                source_id, source_record_key, aircraft_id, route_id,
                origin_airport_id, destination_airport_id, callsign,
                first_seen_at, last_seen_at, actual_departure_at,
                actual_arrival_at, operation_direction, observation_status,
                estimation_status, confidence, raw_snapshot_uri,
                source_observed_at
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                'observed', 'inferred', 0.600, %s, %s
            )
            ON CONFLICT (source_id, source_record_key) DO UPDATE SET
                aircraft_id = EXCLUDED.aircraft_id,
                route_id = EXCLUDED.route_id,
                origin_airport_id = EXCLUDED.origin_airport_id,
                destination_airport_id = EXCLUDED.destination_airport_id,
                callsign = EXCLUDED.callsign,
                first_seen_at = EXCLUDED.first_seen_at,
                last_seen_at = EXCLUDED.last_seen_at,
                actual_departure_at = EXCLUDED.actual_departure_at,
                actual_arrival_at = EXCLUDED.actual_arrival_at,
                raw_snapshot_uri = EXCLUDED.raw_snapshot_uri,
                source_observed_at = EXCLUDED.source_observed_at
            RETURNING id
            """,
            (
                source,
                source_record_key,
                aircraft_id,
                route_id,
                origin_id,
                destination_id,
                (record.get("callsign") or "").strip() or None,
                first_seen,
                last_seen,
                actual_departure,
                actual_arrival,
                direction,
                str(raw_snapshot_uri),
                last_seen or first_seen,
            ),
        )
        operation_id = cursor.fetchone()[0]
    record_callsign_candidate(
        connection,
        operation_id,
        (record.get("callsign") or "").strip() or None,
    )
    return True


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Ingest OpenSky observed flights.")
    parser.add_argument("--airport", required=True, help="ICAO airport code, e.g. RKSI")
    parser.add_argument("--begin", type=date.fromisoformat, required=True)
    parser.add_argument("--end", type=date.fromisoformat, required=True)
    parser.add_argument("--fixture", help="Use a local response fixture instead of the network.")
    args = parser.parse_args()
    args.begin = datetime.combine(args.begin, datetime.min.time(), tzinfo=timezone.utc)
    args.end = datetime.combine(args.end, datetime.min.time(), tzinfo=timezone.utc) + timedelta(days=1)
    if args.end <= args.begin:
        raise ValueError("end must be after begin")
    return args


def run() -> None:
    args = parse_args()
    payload, snapshot = load_or_fetch(args)
    raw_bytes = snapshot.read_bytes()
    checksum = hashlib.sha256(raw_bytes).hexdigest()
    started_at = datetime.now(timezone.utc)

    with closing(psycopg.connect(DATABASE_URL)) as connection:
        source = source_id(connection)
        with connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO ingestion_runs (
                    source_id, started_at, status, input_uri, checksum, byte_count
                ) VALUES (%s, %s, 'running', %s, %s, %s)
                RETURNING id
                """,
                (source, started_at, API_BASE_URL, checksum, len(raw_bytes)),
            )
            run_id = cursor.fetchone()[0]

        imported = 0
        total = 0
        try:
            for direction in ("arrival", "departure"):
                for record in payload.get(f"{direction}s", []):
                    total += 1
                    imported += int(upsert_operation(
                        connection,
                        record,
                        direction,
                        args.airport,
                        source,
                        str(snapshot),
                    ))

            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    UPDATE ingestion_runs
                    SET completed_at = now(), status = 'completed',
                        record_count = %s, imported_count = %s, skipped_count = %s
                    WHERE id = %s
                    """,
                    (total, imported, total - imported, run_id),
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

    print(f"Imported OpenSky flights: records={total} imported={imported} sha256={checksum}")


if __name__ == "__main__":
    run()
