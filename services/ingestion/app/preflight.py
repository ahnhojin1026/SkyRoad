"""Offline cross-file validation before any database write."""

import argparse
import csv
from pathlib import Path

from app.scheduled_services import normalize_flight_row, normalize_service_row


def codes_from_registry(path: Path) -> set[str]:
    codes: set[str] = set()
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            for field in ("iata", "icao"):
                value = row.get(field, "").strip().upper()
                if value:
                    codes.add(value)
    return codes


def validate(airlines_path: Path, services_path: Path, flights_path: Path) -> list[str]:
    errors: list[str] = []
    airline_codes = codes_from_registry(airlines_path)
    services: dict[str, dict[str, object]] = {}
    with services_path.open(encoding="utf-8", newline="") as handle:
        for line, raw in enumerate(csv.DictReader(handle), start=2):
            try:
                row = normalize_service_row(raw)
            except ValueError as error:
                errors.append(f"services:{line}: {error}")
                continue
            key = str(row["source_record_key"] or "")
            if not key:
                errors.append(f"services:{line}: source_record_key is required")
            elif key in services:
                errors.append(f"services:{line}: duplicate source_record_key {key}")
            services[key] = row
            unknown = set(row["airlines"]) - airline_codes
            if unknown:
                errors.append(f"services:{line}: unknown airline codes {sorted(unknown)}")

    flight_keys: set[str] = set()
    with flights_path.open(encoding="utf-8", newline="") as handle:
        for line, raw in enumerate(csv.DictReader(handle), start=2):
            try:
                row = normalize_flight_row(raw)
            except ValueError as error:
                errors.append(f"flights:{line}: {error}")
                continue
            service_key = row["scheduled_service_source_record_key"]
            if service_key and service_key not in services:
                errors.append(f"flights:{line}: unknown service source key {service_key}")
            if row["source_record_key"] in flight_keys:
                errors.append(f"flights:{line}: duplicate source_record_key {row['source_record_key']}")
            flight_keys.add(str(row["source_record_key"]))
            referenced = {str(row["operating_airline"])} | {str(item["airline"]) for item in row["marketing"]}
            unknown = referenced - airline_codes
            if unknown:
                errors.append(f"flights:{line}: unknown airline codes {sorted(unknown)}")
    return errors


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate airline, service, and flight CSVs without DB writes")
    parser.add_argument("airlines", type=Path)
    parser.add_argument("services", type=Path)
    parser.add_argument("flights", type=Path)
    args = parser.parse_args()
    errors = validate(args.airlines, args.services, args.flights)
    if errors:
        print("\n".join(errors))
        raise SystemExit(1)
    print("preflight=ok")


if __name__ == "__main__":
    main()
