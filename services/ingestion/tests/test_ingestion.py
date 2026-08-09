from app.opensky import as_utc, callsign_icao_prefix
from app.ourairports import normalize_airport_type, parse_float, valid_coordinates
from app.scheduled_services import normalize_airline_codes, read_flight_rows, read_service_rows
from app.preflight import validate
from pathlib import Path
from io import StringIO


def test_callsign_prefix_normalization():
    assert callsign_icao_prefix(" aar123 ") == "AAR"
    assert callsign_icao_prefix("JAL 456") == "JAL"
    assert callsign_icao_prefix("12A123") is None
    assert callsign_icao_prefix(None) is None


def test_open_sky_epoch_is_utc():
    assert as_utc(0).isoformat() == "1970-01-01T00:00:00+00:00"


def test_ourairports_normalization():
    assert normalize_airport_type("large_airport") == "airport"
    assert normalize_airport_type("closed_airport") == "closed"
    assert parse_float("37.5") == 37.5
    assert parse_float("") is None
    assert valid_coordinates(37.5, 126.9)
    assert not valid_coordinates(91.0, 126.9)


def test_scheduled_service_row_preserves_total_frequency_and_normalizes_codes():
    rows = read_service_rows(StringIO(
        "origin,destination,frequency_per_week,airlines,via,valid_from,valid_to\n"
        "LHR,PEK,35,BA/CA/CZ,URC,2026-09-01,2026-10-31\n"
    ))
    assert rows[0]["frequency_per_week"] == 35.0
    assert rows[0]["airlines"] == ["BA", "CA", "CZ"]
    assert rows[0]["via"] == ["URC"]
    assert rows[0]["is_direct"] is False


def test_airline_code_normalization_deduplicates():
    assert normalize_airline_codes("ke, KE / oz") == ["KE", "OZ"]


def test_service_row_supports_global_country_and_group_names():
    rows = read_service_rows(StringIO(
        "origin,destination,origin_country,destination_country,frequency_per_week,airlines,valid_from,valid_to\n"
        "Seoul,London,KR,GB,35,KE/OZ,2026-09-01,2026-10-31\n"
    ))
    assert rows[0]["origin"] == "SEOUL"
    assert rows[0]["destination_country"] == "GB"


def test_service_row_separates_origin_and_destination_airports():
    rows = read_service_rows(StringIO(
        "origin,destination,frequency_per_week,airlines,origin_airports,destination_airports,valid_from,valid_to\n"
        'Tokyo,London,35,JL,NRT,"LHR,LGW",2026-09-01,2026-10-31\n'
    ))
    assert rows[0]["origin_airports"] == ["NRT"]
    assert rows[0]["destination_airports"] == ["LHR", "LGW"]


def test_flight_row_keeps_operating_and_marketing_numbers_separate():
    rows = read_flight_rows(StringIO(
        "scheduled_service_source_record_key,operating_airline,operating_flight_number,origin_iata,destination_iata,"
        "departure_local_time,arrival_local_time,departure_timezone,arrival_timezone,"
        "days_of_week,valid_from,valid_to,marketing\n"
        "fixture-service,KE,907,ICN,LHR,13:10,18:20,Asia/Seoul,Europe/London,1234567,"
        "2026-09-01,2026-10-31,DL:1234|AF:7890\n"
    ))
    assert rows[0]["operating_airline"] == "KE"
    assert rows[0]["operating_flight_number"] == "907"
    assert rows[0]["days_of_week"] == [1, 2, 3, 4, 5, 6, 7]
    assert rows[0]["marketing"] == [
        {"airline": "DL", "flight_number": "1234"},
        {"airline": "AF", "flight_number": "7890"},
    ]
    assert rows[0]["scheduled_service_source_record_key"] == "fixture-service"


def test_preflight_accepts_consistent_fixture_files():
    root = Path(__file__).parents[1]
    assert validate(
        root / "fixtures/airlines_registry_sample.csv",
        root / "fixtures/scheduled_services_sample.csv",
        root / "fixtures/scheduled_flights_sample.csv",
    ) == []
