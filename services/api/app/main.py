import os
import json
from contextlib import contextmanager
from datetime import date
from typing import Any, Iterator

import psycopg
from psycopg.rows import dict_row
from fastapi import FastAPI, Header, HTTPException, Query
from pydantic import BaseModel


DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://skyroad:skyroad@localhost:5432/skyroad",
)
ADMIN_TOKEN = os.getenv("SKYROAD_ADMIN_TOKEN")

app = FastAPI(
    title="Sky Road API",
    version="0.1.0",
    description="Canonical airline network data for Sky Road.",
)


class ApproveIdentityReviewRequest(BaseModel):
    airline_id: int
    reviewed_by: str | None = None


class RejectIdentityReviewRequest(BaseModel):
    reviewed_by: str | None = None
    reason: str | None = None


class ApproveCabinConfigurationRequest(BaseModel):
    reviewed_by: str | None = None


class RejectCabinConfigurationRequest(BaseModel):
    reviewed_by: str | None = None
    reason: str | None = None


def require_admin(token: str | None) -> None:
    if not ADMIN_TOKEN:
        raise HTTPException(status_code=503, detail="admin actions are not configured")
    if token != ADMIN_TOKEN:
        raise HTTPException(status_code=401, detail="invalid admin token")


@contextmanager
def get_connection() -> Iterator[psycopg.Connection[Any]]:
    with psycopg.connect(DATABASE_URL, row_factory=dict_row) as connection:
        yield connection


def fetch_all(query: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(query, params)
            return list(cursor.fetchall())


def fetch_one(query: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(query, params)
            return cursor.fetchone()


@app.get("/health")
def health() -> dict[str, str]:
    try:
        fetch_one("SELECT 1 AS ok")
    except psycopg.Error as error:
        raise HTTPException(status_code=503, detail="database unavailable") from error
    return {"status": "ok", "database": "ok"}


@app.get("/airlines")
def list_airlines() -> list[dict[str, Any]]:
    return fetch_all(
        """
        SELECT
            a.id,
            a.legal_name,
            a.commercial_name,
            a.country_code,
            a.status,
            COALESCE(
                jsonb_agg(
                    jsonb_build_object(
                        'namespace', ai.namespace,
                        'value', ai.value,
                        'valid_from', ai.valid_from,
                        'valid_to', ai.valid_to,
                        'confidence', ai.confidence::double precision
                    ) ORDER BY ai.namespace, ai.value
                ) FILTER (WHERE ai.id IS NOT NULL),
                '[]'::jsonb
            ) AS identifiers
        FROM airlines a
        LEFT JOIN airline_identifiers ai ON ai.airline_id = a.id
        GROUP BY a.id
        ORDER BY a.commercial_name
        """
    )


@app.get("/airlines/{airline_id}")
def get_airline(airline_id: int) -> dict[str, Any]:
    airline = fetch_one("SELECT * FROM airlines WHERE id = %s", (airline_id,))
    if airline is None:
        raise HTTPException(status_code=404, detail="airline not found")

    airline["identifiers"] = fetch_all(
        """
        SELECT namespace, value, valid_from, valid_to,
               confidence::double precision AS confidence
        FROM airline_identifiers
        WHERE airline_id = %s
        ORDER BY namespace, value
        """,
        (airline_id,),
    )
    airline["aliases"] = fetch_all(
        """
        SELECT alias, alias_type, language_code, normalized_value,
               valid_from, valid_to,
               confidence::double precision AS confidence
        FROM airline_aliases
        WHERE airline_id = %s
        ORDER BY alias_type, language_code, alias
        """,
        (airline_id,),
    )
    airline["relationships"] = fetch_all(
        """
        SELECT ar.relationship_type, ar.valid_from, ar.valid_to,
               ar.confidence::double precision AS confidence, target.id AS target_airline_id,
               target.commercial_name AS target_airline_name
        FROM airline_relationships ar
        JOIN airlines target ON target.id = ar.to_airline_id
        WHERE ar.from_airline_id = %s
        ORDER BY ar.relationship_type, target.commercial_name
        """,
        (airline_id,),
    )
    return airline


@app.get("/airline-identity-reviews")
def list_airline_identity_reviews(
    status: str = Query(default="pending", pattern="^(pending|approved|rejected)$"),
    limit: int = Query(default=100, ge=1, le=500),
) -> list[dict[str, Any]]:
    return fetch_all(
        """
        SELECT
            r.id,
            r.candidate_name,
            r.candidate_identifier_namespace,
            r.candidate_identifier_value,
            r.status,
            r.reason,
            r.created_at,
            a.id AS candidate_airline_id,
            a.commercial_name AS candidate_airline_name
        FROM airline_identity_reviews r
        LEFT JOIN airlines a ON a.id = r.candidate_airline_id
        WHERE r.status = %s
        ORDER BY r.created_at, r.id
        LIMIT %s
        """,
        (status, limit),
    )


@app.post("/airline-identity-reviews/{review_id}/approve")
def approve_airline_identity_review(
    review_id: int,
    request: ApproveIdentityReviewRequest,
    x_admin_token: str | None = Header(default=None),
) -> dict[str, Any]:
    require_admin(x_admin_token)
    reviewer = request.reviewed_by or "admin"

    with get_connection() as connection:
        review = fetch_one(
            "SELECT * FROM airline_identity_reviews WHERE id = %s",
            (review_id,),
        )
        if review is None:
            raise HTTPException(status_code=404, detail="identity review not found")
        if review["status"] != "pending":
            raise HTTPException(status_code=409, detail="identity review is already resolved")

        airline = fetch_one("SELECT * FROM airlines WHERE id = %s", (request.airline_id,))
        if airline is None:
            raise HTTPException(status_code=404, detail="airline not found")

        namespace = review["candidate_identifier_namespace"]
        value = review["candidate_identifier_value"]
        if namespace and value:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT airline_id FROM airline_identifiers
                    WHERE namespace = %s AND value = %s
                    LIMIT 1
                    """,
                    (namespace, value),
                )
                existing_identifier = cursor.fetchone()
                if existing_identifier and existing_identifier[0] != request.airline_id:
                    raise HTTPException(status_code=409, detail="identifier belongs to another airline")
                if not existing_identifier:
                    cursor.execute(
                        """
                        INSERT INTO airline_identifiers (
                            airline_id, namespace, value, source_id, confidence
                        ) VALUES (%s, %s, %s, %s, 1.000)
                        """,
                        (request.airline_id, namespace, value, review["evidence_source_id"]),
                    )

        candidate_name = (review["candidate_name"] or "").strip()
        if candidate_name and candidate_name.casefold() not in {
            airline["commercial_name"].casefold(),
            airline["legal_name"].casefold(),
        }:
            alias_type = "callsign_name" if namespace == "callsign" else "short_name"
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO airline_aliases (
                        airline_id, alias, alias_type, normalized_value,
                        source_id, confidence
                    ) VALUES (%s, %s, %s, %s, %s, 1.000)
                    ON CONFLICT (airline_id, normalized_value, alias_type) DO NOTHING
                    """,
                    (
                        request.airline_id,
                        candidate_name,
                        alias_type,
                        candidate_name.casefold(),
                        review["evidence_source_id"],
                    ),
                )

        with connection.cursor() as cursor:
            cursor.execute(
                """
                UPDATE airline_identity_reviews
                SET candidate_airline_id = %s,
                    status = 'approved',
                    reviewed_by = %s,
                    reviewed_at = now()
                WHERE id = %s
                """,
                (request.airline_id, reviewer, review_id),
            )
            if namespace == "icao" and value:
                cursor.execute(
                    """
                    UPDATE flight_operations fo
                    SET operating_airline_id = %s
                    WHERE fo.operating_airline_id IS NULL
                      AND fo.id IN (
                          SELECT operation_id FROM airline_match_candidates
                          WHERE airline_id = %s
                            AND match_method = 'callsign_icao_prefix'
                            AND observed_value = %s
                      )
                    """,
                    (request.airline_id, request.airline_id, value.upper()),
                )
                cursor.execute(
                    """
                    UPDATE airline_match_candidates
                    SET status = 'accepted', reviewed_by = %s, reviewed_at = now()
                    WHERE airline_id = %s
                      AND match_method = 'callsign_icao_prefix'
                      AND observed_value = %s
                      AND status = 'proposed'
                    """,
                    (reviewer, request.airline_id, value.upper()),
                )
            cursor.execute(
                """
                INSERT INTO admin_audit_log (actor, action, entity_type, entity_id, payload)
                VALUES (%s, 'identity_review_approved', 'airline_identity_review', %s, %s::jsonb)
                """,
                (
                    reviewer,
                    review_id,
                    json.dumps({
                        "airline_id": request.airline_id,
                        "identifier_namespace": namespace,
                        "identifier_value": value,
                    }),
                ),
            )
        connection.commit()

    return fetch_one("SELECT * FROM airline_identity_reviews WHERE id = %s", (review_id,)) or {}


@app.post("/airline-identity-reviews/{review_id}/reject")
def reject_airline_identity_review(
    review_id: int,
    request: RejectIdentityReviewRequest,
    x_admin_token: str | None = Header(default=None),
) -> dict[str, Any]:
    require_admin(x_admin_token)
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT status FROM airline_identity_reviews WHERE id = %s",
                (review_id,),
            )
            review = cursor.fetchone()
            if review is None:
                raise HTTPException(status_code=404, detail="identity review not found")
            if review["status"] != "pending":
                raise HTTPException(status_code=409, detail="identity review is already resolved")
            cursor.execute(
                """
                UPDATE airline_identity_reviews
                SET status = 'rejected', reason = COALESCE(%s, reason),
                    reviewed_by = %s, reviewed_at = now()
                WHERE id = %s
                """,
                (request.reason, request.reviewed_by or "admin", review_id),
            )
            cursor.execute(
                """
                INSERT INTO admin_audit_log (actor, action, entity_type, entity_id, payload)
                VALUES (%s, 'identity_review_rejected', 'airline_identity_review', %s, %s::jsonb)
                """,
                (
                    request.reviewed_by or "admin",
                    review_id,
                    json.dumps({"reason": request.reason}),
                ),
            )
        connection.commit()
    return fetch_one("SELECT * FROM airline_identity_reviews WHERE id = %s", (review_id,)) or {}


@app.get("/airports")
def list_airports(
    q: str | None = Query(default=None, min_length=1, description="Name, city, or airport code search."),
    country_code: str | None = Query(default=None, min_length=2, max_length=2),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> list[dict[str, Any]]:
    conditions = []
    params: list[Any] = []
    if q is not None:
        conditions.append(
            "(a.name ILIKE %s OR a.city_name ILIKE %s OR EXISTS "
            "(SELECT 1 FROM airport_identifiers search_identifier "
            "WHERE search_identifier.airport_id = a.id "
            "AND search_identifier.value ILIKE %s))"
        )
        search_term = f"%{q}%"
        params.extend([search_term, search_term, search_term])
    if country_code is not None:
        conditions.append("a.country_code = %s")
        params.append(country_code.upper())
    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    params.extend([limit, offset])

    return fetch_all(
        f"""
        SELECT
            a.id,
            a.name,
            a.city_name,
            a.country_code,
            a.timezone,
            ST_Y(a.location::geometry) AS latitude,
            ST_X(a.location::geometry) AS longitude,
            COALESCE(
                jsonb_agg(
                    jsonb_build_object('namespace', ai.namespace, 'value', ai.value)
                    ORDER BY ai.namespace, ai.value
                ) FILTER (WHERE ai.id IS NOT NULL),
                '[]'::jsonb
            ) AS identifiers
        FROM airports a
        LEFT JOIN airport_identifiers ai ON ai.airport_id = a.id
        {where_clause}
        GROUP BY a.id
        ORDER BY a.name
        LIMIT %s OFFSET %s
        """,
        tuple(params),
    )


@app.get("/routes")
def list_routes(
    valid_on: date | None = Query(default=None, description="Date on which a schedule must be valid."),
    airline_id: int | None = Query(default=None),
) -> list[dict[str, Any]]:
    conditions = []
    params: list[Any] = []

    if valid_on is not None:
        conditions.append("fs.valid_from <= %s AND fs.valid_to >= %s")
        params.extend([valid_on, valid_on])
    if airline_id is not None:
        conditions.append("fs.operating_airline_id = %s")
        params.append(airline_id)

    schedule_filter = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    return fetch_all(
        f"""
        SELECT
            r.id,
            origin.id AS origin_airport_id,
            origin.name AS origin_airport_name,
            origin_code.value AS origin_iata,
            destination.id AS destination_airport_id,
            destination.name AS destination_airport_name,
            destination_code.value AS destination_iata,
            r.distance_km::double precision AS distance_km,
            COUNT(DISTINCT fs.id) AS schedule_count
        FROM routes r
        JOIN airports origin ON origin.id = r.origin_airport_id
        JOIN airports destination ON destination.id = r.destination_airport_id
        LEFT JOIN airport_identifiers origin_code
            ON origin_code.airport_id = origin.id AND origin_code.namespace = 'iata'
        LEFT JOIN airport_identifiers destination_code
            ON destination_code.airport_id = destination.id AND destination_code.namespace = 'iata'
        LEFT JOIN flight_schedules fs ON fs.route_id = r.id
        {schedule_filter}
        GROUP BY r.id, origin.id, origin.name, origin_code.value,
                 destination.id, destination.name, destination_code.value
        ORDER BY origin_code.value, destination_code.value
        """,
        tuple(params),
    )


@app.get("/routes/{route_id}/schedules")
def list_route_schedules(
    route_id: int,
    valid_on: date | None = Query(default=None, description="Return schedules valid on this date."),
) -> list[dict[str, Any]]:
    route = fetch_one("SELECT id FROM routes WHERE id = %s", (route_id,))
    if route is None:
        raise HTTPException(status_code=404, detail="route not found")

    if valid_on is None:
        return fetch_all(
            """
            SELECT
                fs.id,
                fs.route_id,
                fs.flight_number,
                operating.commercial_name AS operating_airline,
                marketing.commercial_name AS marketing_airline,
                fs.departure_local_time,
                fs.arrival_local_time,
                fs.departure_timezone,
                fs.arrival_timezone,
                fs.valid_from,
                fs.valid_to,
                fs.days_of_week,
                fs.aircraft_type_code,
                fs.service_type,
                fs.confidence::double precision AS confidence,
                fs.estimation_status,
                ds.provider AS source_provider,
                ds.name AS source_name,
                ds.source_url
            FROM flight_schedules fs
            JOIN airlines operating ON operating.id = fs.operating_airline_id
            LEFT JOIN airlines marketing ON marketing.id = fs.marketing_airline_id
            LEFT JOIN data_sources ds ON ds.id = fs.source_id
            WHERE fs.route_id = %s
            ORDER BY fs.departure_local_time, fs.flight_number
            """,
            (route_id,),
        )

    return fetch_all(
        """
        SELECT
            fs.id,
            fs.route_id,
            fs.flight_number,
            operating.commercial_name AS operating_airline,
            marketing.commercial_name AS marketing_airline,
            fs.departure_local_time,
            fs.arrival_local_time,
            fs.departure_timezone,
            fs.arrival_timezone,
            fs.valid_from,
            fs.valid_to,
            fs.days_of_week,
            fs.aircraft_type_code,
            fs.service_type,
            fs.confidence::double precision AS confidence,
            fs.estimation_status,
            ds.provider AS source_provider,
            ds.name AS source_name,
            ds.source_url
        FROM flight_schedules fs
        JOIN airlines operating ON operating.id = fs.operating_airline_id
        LEFT JOIN airlines marketing ON marketing.id = fs.marketing_airline_id
        LEFT JOIN data_sources ds ON ds.id = fs.source_id
        WHERE fs.route_id = %s
          AND fs.valid_from <= %s
          AND fs.valid_to >= %s
        ORDER BY fs.departure_local_time, fs.flight_number
        """,
        (route_id, valid_on, valid_on),
    )


@app.get("/sources/{source_id}")
def get_source(source_id: int) -> dict[str, Any]:
    source = fetch_one("SELECT * FROM data_sources WHERE id = %s", (source_id,))
    if source is None:
        raise HTTPException(status_code=404, detail="source not found")

    source["provenance_record_count"] = fetch_one(
        "SELECT COUNT(*) AS count FROM provenance_records WHERE source_id = %s",
        (source_id,),
    )["count"]
    return source


@app.get("/cabin-configurations")
def list_cabin_configurations(
    status: str = Query(default="approved", pattern="^(pending|approved|rejected)$"),
    airline_id: int | None = Query(default=None),
) -> list[dict[str, Any]]:
    conditions = ["cc.review_status = %s"]
    params: list[Any] = [status]
    if airline_id is not None:
        conditions.append("cc.airline_id = %s")
        params.append(airline_id)
    return fetch_all(
        f"""
        SELECT cc.id, airline.commercial_name AS airline,
               at.manufacturer, at.model, cc.configuration_code,
               cc.first_class_seats, cc.business_class_seats,
               cc.premium_economy_seats, cc.economy_class_seats,
               cc.total_seats, cc.reported_total_seats,
               cc.valid_from, cc.valid_to, cc.confidence::double precision AS confidence,
               cc.review_status, cc.reviewed_by, cc.reviewed_at, cc.review_note,
               source.provider AS source_provider, source.name AS source_name,
               source.source_url
        FROM cabin_configurations cc
        JOIN airlines airline ON airline.id = cc.airline_id
        JOIN aircraft_types at ON at.id = cc.aircraft_type_id
        LEFT JOIN data_sources source ON source.id = cc.source_id
        WHERE {' AND '.join(conditions)}
        ORDER BY airline.commercial_name, at.model, cc.configuration_code
        """,
        tuple(params),
    )


@app.post("/cabin-configurations/{configuration_id}/approve")
def approve_cabin_configuration(
    configuration_id: int,
    request: ApproveCabinConfigurationRequest,
    x_admin_token: str | None = Header(default=None),
) -> dict[str, Any]:
    require_admin(x_admin_token)
    reviewer = request.reviewed_by or "admin"
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT review_status FROM cabin_configurations WHERE id=%s", (configuration_id,))
            configuration = cursor.fetchone()
            if configuration is None:
                raise HTTPException(status_code=404, detail="cabin configuration not found")
            if configuration["review_status"] != "pending":
                raise HTTPException(status_code=409, detail="cabin configuration is already resolved")
            cursor.execute(
                "UPDATE cabin_configurations SET review_status='approved', reviewed_by=%s, reviewed_at=now(), review_note=NULL WHERE id=%s",
                (reviewer, configuration_id),
            )
            cursor.execute(
                "INSERT INTO admin_audit_log (actor, action, entity_type, entity_id, payload) VALUES (%s, 'cabin_configuration_approved', 'cabin_configuration', %s, '{}'::jsonb)",
                (reviewer, configuration_id),
            )
        connection.commit()
    return fetch_one("SELECT * FROM cabin_configurations WHERE id=%s", (configuration_id,)) or {}


@app.post("/cabin-configurations/{configuration_id}/reject")
def reject_cabin_configuration(
    configuration_id: int,
    request: RejectCabinConfigurationRequest,
    x_admin_token: str | None = Header(default=None),
) -> dict[str, Any]:
    require_admin(x_admin_token)
    reviewer = request.reviewed_by or "admin"
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT review_status FROM cabin_configurations WHERE id=%s", (configuration_id,))
            configuration = cursor.fetchone()
            if configuration is None:
                raise HTTPException(status_code=404, detail="cabin configuration not found")
            if configuration["review_status"] != "pending":
                raise HTTPException(status_code=409, detail="cabin configuration is already resolved")
            cursor.execute(
                "UPDATE cabin_configurations SET review_status='rejected', reviewed_by=%s, reviewed_at=now(), review_note=%s WHERE id=%s",
                (reviewer, request.reason, configuration_id),
            )
            cursor.execute(
                "INSERT INTO admin_audit_log (actor, action, entity_type, entity_id, payload) VALUES (%s, 'cabin_configuration_rejected', 'cabin_configuration', %s, jsonb_build_object('reason', %s))",
                (reviewer, configuration_id, request.reason),
            )
        connection.commit()
    return fetch_one("SELECT * FROM cabin_configurations WHERE id=%s", (configuration_id,)) or {}


@app.get("/scheduled-services")
def list_scheduled_services(
    valid_on: date | None = Query(default=None),
    origin: str | None = Query(default=None, min_length=3, max_length=3),
    destination: str | None = Query(default=None, min_length=3, max_length=3),
    airline_id: int | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> list[dict[str, Any]]:
    conditions = []
    params: list[Any] = []
    if valid_on is not None:
        conditions.append("ss.valid_from <= %s AND ss.valid_to >= %s")
        params.extend([valid_on, valid_on])
    if origin is not None:
        conditions.append("EXISTS (SELECT 1 FROM location_group_members origin_member JOIN airport_identifiers origin_identifier ON origin_identifier.airport_id = origin_member.airport_id WHERE origin_member.location_group_id = ss.origin_location_group_id AND origin_identifier.namespace = 'iata' AND origin_identifier.value = %s)")
        params.append(origin.upper())
    if destination is not None:
        conditions.append("EXISTS (SELECT 1 FROM location_group_members destination_member JOIN airport_identifiers destination_identifier ON destination_identifier.airport_id = destination_member.airport_id WHERE destination_member.location_group_id = ss.destination_location_group_id AND destination_identifier.namespace = 'iata' AND destination_identifier.value = %s)")
        params.append(destination.upper())
    if airline_id is not None:
        conditions.append("EXISTS (SELECT 1 FROM scheduled_service_airlines filter_airline WHERE filter_airline.scheduled_service_id = ss.id AND filter_airline.airline_id = %s)")
        params.append(airline_id)
    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    params.extend([limit, offset])
    return fetch_all(
        f"""
        SELECT
            ss.id,
            origin.name AS origin,
            destination.name AS destination,
            ss.frequency::double precision AS frequency,
            ss.frequency_unit,
            ss.is_direct,
            ss.valid_from,
            ss.valid_to,
            ss.season,
            ss.launch_note,
            ss.confidence::double precision AS confidence,
            ss.estimation_status,
            source.provider AS source_provider,
            source.name AS source_name,
            source.source_url,
            COALESCE((SELECT jsonb_agg(jsonb_build_object(
                'id', airline.id, 'name', airline.commercial_name,
                'role', service_airline.role
            ) ORDER BY airline.commercial_name)
            FROM scheduled_service_airlines service_airline
            JOIN airlines airline ON airline.id = service_airline.airline_id
            WHERE service_airline.scheduled_service_id = ss.id), '[]'::jsonb) AS airlines,
            COALESCE((SELECT jsonb_agg(jsonb_build_object(
                'sequence', stop.stop_sequence,
                'airport_id', stop.airport_id,
                'location_group_id', stop.location_group_id,
                'note', stop.note
            ) ORDER BY stop.stop_sequence)
            FROM scheduled_service_stops stop
            WHERE stop.scheduled_service_id = ss.id), '[]'::jsonb) AS stops
            ,COALESCE((SELECT jsonb_agg(jsonb_build_object(
                'role', endpoint.endpoint_role,
                'airport_id', endpoint.airport_id,
                'iata', airport_code.value,
                'airport_name', airport.name,
                'confidence', endpoint.confidence::double precision
            ) ORDER BY endpoint.endpoint_role, airport_code.value)
            FROM scheduled_service_endpoints endpoint
            JOIN airports airport ON airport.id = endpoint.airport_id
            LEFT JOIN airport_identifiers airport_code
              ON airport_code.airport_id = airport.id AND airport_code.namespace = 'iata'
            WHERE endpoint.scheduled_service_id = ss.id), '[]'::jsonb) AS endpoints
        FROM scheduled_services ss
        JOIN location_groups origin ON origin.id = ss.origin_location_group_id
        JOIN location_groups destination ON destination.id = ss.destination_location_group_id
        LEFT JOIN data_sources source ON source.id = ss.source_id
        {where_clause}
        ORDER BY origin.name, destination.name, ss.valid_from, ss.id
        LIMIT %s OFFSET %s
        """,
        tuple(params),
    )


@app.get("/scheduled-services/{service_id}/capacity")
def get_scheduled_service_capacity(service_id: int) -> dict[str, Any]:
    service = fetch_one(
        """
        SELECT ss.id, origin.name AS origin, destination.name AS destination,
               ss.frequency, ss.frequency_unit, ss.valid_from, ss.valid_to,
               ss.confidence::double precision AS confidence, ss.estimation_status
        FROM scheduled_services ss
        JOIN location_groups origin ON origin.id = ss.origin_location_group_id
        JOIN location_groups destination ON destination.id = ss.destination_location_group_id
        WHERE ss.id = %s
        """,
        (service_id,),
    )
    if service is None:
        raise HTTPException(status_code=404, detail="scheduled service not found")

    service["equipment"] = fetch_all(
        """
        SELECT ste.id, at.manufacturer, at.model, ste.frequency::double precision AS frequency,
               ste.valid_from, ste.valid_to,
               ste.confidence::double precision AS confidence,
               ste.estimation_status,
               COALESCE(jsonb_agg(jsonb_build_object(
                   'airline_id', cc.airline_id,
                   'airline_name', airline.commercial_name,
                   'first', cc.first_class_seats,
                   'business', cc.business_class_seats,
                   'premium_economy', cc.premium_economy_seats,
                   'economy', cc.economy_class_seats,
                   'total', cc.total_seats,
                   'confidence', cc.confidence::double precision
               ) ORDER BY airline.commercial_name) FILTER (WHERE cc.id IS NOT NULL), '[]'::jsonb) AS cabin_configurations
        FROM scheduled_service_equipment ste
        JOIN aircraft_types at ON at.id = ste.aircraft_type_id
        LEFT JOIN cabin_configurations cc
          ON cc.aircraft_type_id = ste.aircraft_type_id
         AND cc.valid_from <= ste.valid_to AND cc.valid_to >= ste.valid_from
         AND cc.review_status = 'approved'
        LEFT JOIN airlines airline ON airline.id = cc.airline_id
        WHERE ste.scheduled_service_id = %s
        GROUP BY ste.id, at.manufacturer, at.model, ste.frequency,
                 ste.valid_from, ste.valid_to, ste.confidence, ste.estimation_status
        ORDER BY ste.valid_from, at.model
        """,
        (service_id,),
    )
    service["observations"] = fetch_all(
        """
        SELECT id, observation_period_start, observation_period_end,
               frequency::double precision AS frequency,
               (frequency * first_class_seats_per_flight)::double precision AS first_class_weekly_seats,
               (frequency * business_class_seats_per_flight)::double precision AS business_class_weekly_seats,
               (frequency * premium_economy_seats_per_flight)::double precision AS premium_economy_weekly_seats,
               (frequency * economy_class_seats_per_flight)::double precision AS economy_class_weekly_seats,
               (frequency * (first_class_seats_per_flight + business_class_seats_per_flight + premium_economy_seats_per_flight + economy_class_seats_per_flight))::double precision AS total_weekly_seats,
               confidence::double precision AS confidence, estimation_status, method, notes
        FROM capacity_observations
        WHERE scheduled_service_id = %s
        ORDER BY observation_period_start DESC, id DESC
        """,
        (service_id,),
    )
    return service


@app.get("/scheduled-services/{service_id}/legs")
def list_scheduled_service_legs(service_id: int) -> list[dict[str, Any]]:
    service = fetch_one("SELECT id FROM scheduled_services WHERE id = %s", (service_id,))
    if service is None:
        raise HTTPException(status_code=404, detail="scheduled service not found")
    return fetch_all(
        """
        SELECT
            sl.id,
            sl.leg_sequence,
            origin_code.value AS origin_iata,
            origin.name AS origin_airport_name,
            destination_code.value AS destination_iata,
            destination.name AS destination_airport_name,
            sl.frequency::double precision AS frequency,
            sl.is_operated_segment,
            sl.valid_from,
            sl.valid_to,
            sl.confidence::double precision AS confidence,
            sl.estimation_status,
            sl.note,
            source.provider AS source_provider,
            source.name AS source_name,
            source.source_url
        FROM service_legs sl
        JOIN airports origin ON origin.id = sl.origin_airport_id
        JOIN airports destination ON destination.id = sl.destination_airport_id
        LEFT JOIN airport_identifiers origin_code
          ON origin_code.airport_id = origin.id AND origin_code.namespace = 'iata'
        LEFT JOIN airport_identifiers destination_code
          ON destination_code.airport_id = destination.id AND destination_code.namespace = 'iata'
        LEFT JOIN data_sources source ON source.id = sl.source_id
        WHERE sl.scheduled_service_id = %s
        ORDER BY sl.leg_sequence
        """,
        (service_id,),
    )


@app.get("/scheduled-services/{service_id}/flights")
def list_scheduled_service_flights(service_id: int, valid_on: date | None = Query(default=None)) -> list[dict[str, Any]]:
    service = fetch_one("SELECT id FROM scheduled_services WHERE id = %s", (service_id,))
    if service is None:
        raise HTTPException(status_code=404, detail="scheduled service not found")
    validity = "" if valid_on is None else "AND sf.valid_from <= %s AND sf.valid_to >= %s"
    params: tuple[Any, ...] = (service_id,) if valid_on is None else (service_id, valid_on, valid_on)
    return fetch_all(
        f"""
        SELECT sf.id, operating.commercial_name AS operating_airline,
               sf.operating_flight_number, sf.departure_local_time,
               sf.arrival_local_time, sf.departure_timezone, sf.arrival_timezone,
               sf.days_of_week, sf.valid_from, sf.valid_to, sf.aircraft_type_code,
               origin_code.value AS origin_iata,
               destination_code.value AS destination_iata,
               sf.confidence::double precision AS confidence, sf.estimation_status,
               COALESCE((SELECT jsonb_agg(jsonb_build_object(
                   'airline', marketing.commercial_name,
                   'flight_number', sfm.marketing_flight_number
               ) ORDER BY marketing.commercial_name, sfm.marketing_flight_number)
               FROM scheduled_flight_marketing sfm
               JOIN airlines marketing ON marketing.id = sfm.marketing_airline_id
               WHERE sfm.scheduled_flight_id = sf.id), '[]'::jsonb) AS marketing_flights,
               source.provider AS source_provider, source.name AS source_name, source.source_url
        FROM scheduled_flights sf
        JOIN airlines operating ON operating.id = sf.operating_airline_id
        LEFT JOIN scheduled_flight_endpoints origin_endpoint
          ON origin_endpoint.scheduled_flight_id = sf.id AND origin_endpoint.endpoint_role = 'origin'
        LEFT JOIN scheduled_flight_endpoints destination_endpoint
          ON destination_endpoint.scheduled_flight_id = sf.id AND destination_endpoint.endpoint_role = 'destination'
        LEFT JOIN airport_identifiers origin_code
          ON origin_code.airport_id = origin_endpoint.airport_id AND origin_code.namespace = 'iata'
        LEFT JOIN airport_identifiers destination_code
          ON destination_code.airport_id = destination_endpoint.airport_id AND destination_code.namespace = 'iata'
        LEFT JOIN data_sources source ON source.id = sf.source_id
        WHERE sf.scheduled_service_id = %s {validity}
        ORDER BY sf.departure_local_time, sf.operating_flight_number
        """,
        params,
    )


@app.get("/operations")
def list_operations(
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
    airport_icao: str | None = Query(default=None, min_length=3, max_length=4),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> list[dict[str, Any]]:
    conditions = []
    params: list[Any] = []
    if from_date is not None:
        conditions.append("fo.first_seen_at >= %s")
        params.append(from_date)
    if to_date is not None:
        conditions.append("fo.first_seen_at < (%s::date + INTERVAL '1 day')")
        params.append(to_date)
    if airport_icao is not None:
        conditions.append("(origin_code.value = %s OR destination_code.value = %s)")
        params.extend([airport_icao.upper(), airport_icao.upper()])

    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    params.extend([limit, offset])
    return fetch_all(
        f"""
        SELECT
            fo.id,
            ac.icao24,
            fo.callsign,
            fo.operation_direction,
            fo.first_seen_at,
            fo.last_seen_at,
            fo.actual_departure_at,
            fo.actual_arrival_at,
            origin_code.value AS origin_icao,
            destination_code.value AS destination_icao,
            fo.observation_status,
            fo.estimation_status,
            fo.confidence::double precision AS confidence,
            ds.provider AS source_provider,
            ds.name AS source_name,
            fo.raw_snapshot_uri
        FROM flight_operations fo
        LEFT JOIN aircraft ac ON ac.id = fo.aircraft_id
        LEFT JOIN airport_identifiers origin_code
            ON origin_code.airport_id = fo.origin_airport_id AND origin_code.namespace = 'icao'
        LEFT JOIN airport_identifiers destination_code
            ON destination_code.airport_id = fo.destination_airport_id AND destination_code.namespace = 'icao'
        JOIN data_sources ds ON ds.id = fo.source_id
        {where_clause}
        ORDER BY fo.first_seen_at DESC, fo.id DESC
        LIMIT %s OFFSET %s
        """,
        tuple(params),
    )


@app.get("/operations/{operation_id}/airline-candidates")
def list_operation_airline_candidates(operation_id: int) -> list[dict[str, Any]]:
    operation = fetch_one("SELECT id FROM flight_operations WHERE id = %s", (operation_id,))
    if operation is None:
        raise HTTPException(status_code=404, detail="operation not found")
    return fetch_all(
        """
        SELECT
            c.id,
            c.operation_id,
            c.airline_id,
            a.commercial_name AS airline_name,
            c.match_method,
            c.observed_value,
            c.confidence::double precision AS confidence,
            c.status,
            c.evidence,
            c.created_at,
            c.reviewed_by,
            c.reviewed_at
        FROM airline_match_candidates c
        JOIN airlines a ON a.id = c.airline_id
        WHERE c.operation_id = %s
        ORDER BY c.confidence DESC, a.commercial_name
        """,
        (operation_id,),
    )
