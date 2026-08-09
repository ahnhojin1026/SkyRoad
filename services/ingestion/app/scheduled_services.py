"""Normalize aggregate scheduled-service rows before database loading.

The loader deliberately keeps carrier frequency separate from the list of
participating airlines. A row such as ``35|JL,NH,BA`` means 35 total weekly
frequencies, not 35 frequencies for each carrier.
"""

import csv
from datetime import date
from io import TextIOBase


REQUIRED_COLUMNS = {
    "origin",
    "destination",
    "frequency_per_week",
    "airlines",
    "valid_from",
    "valid_to",
}


def parse_iso_date(value: str, field_name: str) -> date:
    try:
        return date.fromisoformat(value.strip())
    except ValueError as error:
        raise ValueError(f"{field_name} must be an ISO date: {value!r}") from error


def normalize_airline_codes(value: str) -> list[str]:
    return sorted({code.strip().upper() for code in value.replace("/", ",").split(",") if code.strip()})


def normalize_service_row(row: dict[str, str]) -> dict[str, object]:
    missing = REQUIRED_COLUMNS - set(row)
    if missing:
        raise ValueError(f"missing columns: {', '.join(sorted(missing))}")
    try:
        frequency = float(row["frequency_per_week"])
    except ValueError as error:
        raise ValueError("frequency_per_week must be numeric") from error
    if frequency < 0:
        raise ValueError("frequency_per_week must be non-negative")

    origin = row["origin"].strip().upper()
    destination = row["destination"].strip().upper()
    if not origin or not destination or origin == destination:
        raise ValueError("origin and destination must be different non-empty codes")

    valid_from = parse_iso_date(row["valid_from"], "valid_from")
    valid_to = parse_iso_date(row["valid_to"], "valid_to")
    if valid_to < valid_from:
        raise ValueError("valid_to must not precede valid_from")

    via = [code.strip().upper() for code in row.get("via", "").split(",") if code.strip()]
    direct_value = row.get("is_direct", "").strip().lower()
    is_direct = (not via) if not direct_value else direct_value in {"1", "true", "yes"}

    return {
        "origin": origin,
        "destination": destination,
        "frequency_per_week": frequency,
        "airlines": normalize_airline_codes(row["airlines"]),
        "airport_variants": [code.strip().upper() for code in row.get("airport_variants", "").split(",") if code.strip()],
        "origin_airports": [code.strip().upper() for code in row.get("origin_airports", "").split(",") if code.strip()],
        "destination_airports": [code.strip().upper() for code in row.get("destination_airports", "").split(",") if code.strip()],
        "via": via,
        "is_direct": is_direct,
        "valid_from": valid_from,
        "valid_to": valid_to,
        "season": row.get("season", "").strip() or None,
        "launch_note": row.get("launch_note", "").strip() or None,
        "source_record_key": row.get("source_record_key", "").strip() or None,
        "origin_country": row.get("origin_country", "").strip().upper() or None,
        "destination_country": row.get("destination_country", "").strip().upper() or None,
    }


def read_service_rows(handle: TextIOBase) -> list[dict[str, object]]:
    return [normalize_service_row(row) for row in csv.DictReader(handle)]


FLIGHT_REQUIRED_COLUMNS = {
    "operating_airline",
    "operating_flight_number",
    "origin_iata",
    "destination_iata",
    "departure_local_time",
    "arrival_local_time",
    "departure_timezone",
    "arrival_timezone",
    "days_of_week",
    "valid_from",
    "valid_to",
}


def normalize_days(value: str) -> list[int]:
    normalized = value.replace(",", "").replace(" ", "")
    if not normalized or any(day not in "1234567" for day in normalized):
        raise ValueError("days_of_week must contain digits 1 through 7")
    return sorted({int(day) for day in normalized})


def normalize_flight_row(row: dict[str, str]) -> dict[str, object]:
    missing = FLIGHT_REQUIRED_COLUMNS - set(row)
    if missing:
        raise ValueError(f"missing columns: {', '.join(sorted(missing))}")

    service_id_value = row.get("scheduled_service_id", "").strip()
    service_key = row.get("scheduled_service_source_record_key", "").strip()
    if not service_id_value and not service_key:
        raise ValueError("scheduled_service_id or scheduled_service_source_record_key is required")
    scheduled_service_id = None
    if service_id_value:
        try:
            scheduled_service_id = int(service_id_value)
        except ValueError as error:
            raise ValueError("scheduled_service_id must be an integer") from error
        if scheduled_service_id <= 0:
            raise ValueError("scheduled_service_id must be positive")

    operating_airline = row["operating_airline"].strip().upper()
    flight_number = row["operating_flight_number"].strip().upper()
    if not operating_airline or not flight_number:
        raise ValueError("operating airline and flight number are required")
    if not row["departure_local_time"].strip() or not row["arrival_local_time"].strip():
        raise ValueError("local departure and arrival times are required")

    valid_from = parse_iso_date(row["valid_from"], "valid_from")
    valid_to = parse_iso_date(row["valid_to"], "valid_to")
    if valid_to < valid_from:
        raise ValueError("valid_to must not precede valid_from")

    marketing = []
    for item in row.get("marketing", "").split("|"):
        if not item.strip():
            continue
        try:
            airline, number = item.split(":", 1)
        except ValueError as error:
            raise ValueError("marketing must use AIRLINE:FLIGHT format") from error
        marketing.append({"airline": airline.strip().upper(), "flight_number": number.strip().upper()})

    return {
        "scheduled_service_id": scheduled_service_id,
        "scheduled_service_source_record_key": service_key or None,
        "operating_airline": operating_airline,
        "operating_flight_number": flight_number,
        "origin_iata": row["origin_iata"].strip().upper(),
        "destination_iata": row["destination_iata"].strip().upper(),
        "departure_local_time": row["departure_local_time"].strip(),
        "arrival_local_time": row["arrival_local_time"].strip(),
        "departure_timezone": row["departure_timezone"].strip(),
        "arrival_timezone": row["arrival_timezone"].strip(),
        "days_of_week": normalize_days(row["days_of_week"]),
        "valid_from": valid_from,
        "valid_to": valid_to,
        "aircraft_type_code": row.get("aircraft_type_code", "").strip().upper() or None,
        "marketing": marketing,
        "source_record_key": row.get("source_record_key", "").strip() or f"{operating_airline}:{flight_number}:{row['origin_iata'].strip().upper()}:{row['destination_iata'].strip().upper()}",
    }


def read_flight_rows(handle: TextIOBase) -> list[dict[str, object]]:
    return [normalize_flight_row(row) for row in csv.DictReader(handle)]
