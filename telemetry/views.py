import json

from django.contrib.auth import get_user_model
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import render
from django.test import RequestFactory
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from core.audit import log_event
from core.models import (
    AuditEvent,
    CriticalPoint,
    Organization,
    Role,
    TelemetryReading,
    TestSession,
    Vehicle,
)
from core.permissions import mask_vin, role_required

from .detection import detect_critical_points
from .quality import VIN_REGEX, _parse_iso_dt, validate_telemetry_payload
from .simulator import SIMULATION_PROFILES, build_simulated_payload

User = get_user_model()
INVALID_VIN_PLACEHOLDER = "INVALID_VIN_PLACEHOLDER"


def _resolve_vehicle_for_session(raw_vin: object) -> Vehicle:
    """Повертає або створює Vehicle (owner=None для нових VIN); безпечний фолбек для невалідного VIN."""
    # TBD-01: пакет із VIN, що не проходить Q1, прив'язуємо до одного службового запису,
    # щоб невалідні VIN не потрапляли в таблицю Vehicle як окремі «авто».
    if isinstance(raw_vin, str) and VIN_REGEX.match(raw_vin.strip()):
        vin_value = raw_vin.strip()
    else:
        vin_value = INVALID_VIN_PLACEHOLDER

    vehicle, _ = Vehicle.objects.get_or_create(
        vin=vin_value,
        defaults={
            "owner": None,
            "make": "Невідомо",
            "model": "Невідомо",
            "year": 2020,
        },
    )
    return vehicle


@csrf_exempt
@require_POST
def ingest_telemetry(request):
    """
    POST /api/v1/telemetry/
    Приймає пакет телеметрії від тестового стенда, авторизує за X-Station-Key,
    перевіряє якість (Q1–Q6), визначає критичні точки та пише аудит.
    """
    api_key = (request.headers.get("X-Station-Key") or "").strip()
    station = (
        Organization.objects.filter(
            api_key=api_key, kind=Organization.Kind.TEST_STATION
        ).first()
        if api_key
        else None
    )
    if station is None:
        return JsonResponse(
            {"status": "error", "error": "Невірний або відсутній X-Station-Key."},
            status=401,
        )

    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        payload = None

    errors = validate_telemetry_payload(payload)
    payload_dict = payload if isinstance(payload, dict) else {}

    raw_vin = payload_dict.get("vin", "")
    op_username = payload_dict.get("operator_username", "")
    operator = (
        User.objects.filter(username=op_username).first()
        if isinstance(op_username, str) and op_username
        else None
    )
    started_at = _parse_iso_dt(payload_dict.get("test_started_at")) or timezone.now()
    dtc_codes = payload_dict.get("dtc_codes")
    if not isinstance(dtc_codes, list):
        dtc_codes = []

    with transaction.atomic():
        vehicle = _resolve_vehicle_for_session(raw_vin)

        if errors:
            session = TestSession.objects.create(
                vehicle=vehicle,
                station=station,
                operator=operator,
                started_at=started_at,
                status=TestSession.Status.REJECTED,
                quality_errors=errors,
                dtc_codes=[str(c) for c in dtc_codes],
            )
            log_event(
                AuditEvent.Action.QUALITY_REJECT,
                AuditEvent.Result.DENIED,
                actor=None,
                actor_label=station.name,
                object_type="TestSession",
                object_id=session.id,
                details={"vin": mask_vin(raw_vin) if isinstance(raw_vin, str) and VIN_REGEX.match(raw_vin) else str(raw_vin)[:20], "errors": errors},
            )
            return JsonResponse(
                {"status": "rejected", "errors": errors},
                status=422,
            )

        session = TestSession.objects.create(
            vehicle=vehicle,
            station=station,
            operator=operator,
            started_at=started_at,
            status=TestSession.Status.ANALYZED,
            quality_errors=[],
            dtc_codes=[str(c) for c in dtc_codes],
        )

        readings_data = payload_dict["readings"]
        TelemetryReading.objects.bulk_create(
            [
                TelemetryReading(
                    session=session,
                    parameter=r["parameter"],
                    position=r.get("position", "") or "",
                    value=float(r["value"]),
                    unit=r["unit"],
                    recorded_at=_parse_iso_dt(r["recorded_at"]),
                )
                for r in readings_data
            ]
        )

        findings = detect_critical_points(readings_data, dtc_codes)
        CriticalPoint.objects.bulk_create(
            [CriticalPoint(session=session, **finding) for finding in findings]
        )

        log_event(
            AuditEvent.Action.TELEMETRY_UPLOAD,
            AuditEvent.Result.SUCCESS,
            actor=None,
            actor_label=station.name,
            object_type="TestSession",
            object_id=session.id,
            details={
                "vin": mask_vin(vehicle.vin),
                "readings_count": len(readings_data),
                "critical_points": len(findings),
            },
        )

    return JsonResponse(
        {
            "session_id": session.id,
            "status": "analyzed",
            "critical_points": len(findings),
        },
        status=201,
    )


@role_required(Role.STATION_OPERATOR)
def station_dashboard(request):
    """Сторінка /station/ для оператора тестової станції."""
    profile = getattr(request.user, "profile", None)
    station = profile.organization if profile else None
    sim_result = None
    selected_profile = "healthy"
    vin_input = "WVWZZZ1JZXW000001"

    if request.method == "POST":
        selected_profile = request.POST.get("profile", "healthy")
        vin_input = (request.POST.get("vin") or "WVWZZZ1JZXW000001").strip()

        if station is None or not station.api_key:
            sim_result = {
                "http_status": 401,
                "body": {"status": "error", "error": "Для станції не налаштовано api_key."},
            }
        elif selected_profile not in SIMULATION_PROFILES:
            sim_result = {
                "http_status": 400,
                "body": {"status": "error", "error": "Невідомий профіль симуляції."},
            }
        else:
            payload = build_simulated_payload(
                vin=vin_input,
                profile=selected_profile,
                operator_username=request.user.username,
            )
            rf = RequestFactory()
            api_request = rf.post(
                "/api/v1/telemetry/",
                data=json.dumps(payload),
                content_type="application/json",
                HTTP_X_STATION_KEY=station.api_key,
            )
            api_response = ingest_telemetry(api_request)
            sim_result = {
                "http_status": api_response.status_code,
                "body": json.loads(api_response.content.decode("utf-8")),
            }

    sessions = (
        TestSession.objects.filter(station=station)
        .select_related("vehicle", "operator")
        .prefetch_related("critical_points")[:30]
        if station is not None
        else TestSession.objects.none()
    )

    return render(
        request,
        "telemetry/station.html",
        {
            "station": station,
            "sessions": sessions,
            "profiles": SIMULATION_PROFILES,
            "selected_profile": selected_profile,
            "vin_input": vin_input,
            "sim_result": sim_result,
        },
    )
