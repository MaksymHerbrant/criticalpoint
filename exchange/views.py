"""Представлення керованого обміну даними (UC-04, KAN-44).

Маршрути:
- /exchange/request/   — форма запиту даних за VIN, обсягом і метою
- /exchange/requests/  — історія власних запитів споживача
- /exchange/view/<id>/ — перегляд даних за обсягом і роллю (з повторною перевіркою політики)
"""
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from core.audit import log_event
from core.models import AuditEvent, Consent, DataRequest, Role, TestSession, Vehicle
from core.permissions import mask_vin, role_required, user_role

from .forms import SCOPE_HELP, DataRequestForm
from .policy import can_access, get_active_consent

consumer_required = role_required(Role.MECHANIC, Role.INSURER, Role.INSPECTOR)

TEST_ORDER = ("-started_at", "-pk")

PARAMETER_LABELS = {
    "brake_pad_mm": "Гальмівні колодки",
    "brake_efficiency_pct": "Ефективність гальм",
    "brake_fluid_moisture_pct": "Вологість гальмівної рідини",
    "tire_tread_mm": "Глибина протектора",
    "tire_pressure_kpa": "Тиск у шинах",
    "shock_efficiency_pct": "Ефективність амортизаторів",
    "battery_voltage_v": "Напруга акумулятора",
    "coolant_temp_c": "Температура охолоджувальної рідини",
}

POSITION_LABELS = {
    "FL": "переднє ліве",
    "FR": "переднє праве",
    "RL": "заднє ліве",
    "RR": "заднє праве",
}

VERDICTS = {
    "ok": ("ok", "Справний", "Критичних точок не виявлено."),
    "warning": ("warning", "Потрібна увага", "Є попередження: варто запланувати обслуговування."),
    "critical": ("critical", "Критично", "Є критичні точки: авто потребує ремонту."),
    "rejected": ("", "Дані відхилено", "Пакет телеметрії не пройшов перевірку якості."),
}


def _safe_vin(vin):
    if not vin or len(vin) < 6:
        return "***"
    return mask_vin(vin)


def _format_critical_points(session):
    if session is None:
        return []
    points = sorted(
        session.critical_points.all(),
        key=lambda cp: (cp.severity != "critical", cp.component, cp.parameter, cp.position),
    )
    rows = []
    for cp in points:
        label = (
            PARAMETER_LABELS.get(cp.parameter, cp.parameter)
            if cp.value is not None
            else f"Код несправності {cp.parameter}"
        )
        rows.append({
            "severity": cp.severity,
            "severity_display": cp.get_severity_display(),
            "component": cp.component,
            "parameter": cp.parameter,
            "label": label,
            "position": cp.position,
            "position_label": POSITION_LABELS.get(cp.position, ""),
            "value": cp.value,
            "threshold": cp.threshold,
            "description": cp.description,
        })
    return rows


def _format_readings(session):
    if session is None:
        return []
    rows = []
    for r in session.readings.all().order_by("parameter", "position", "recorded_at"):
        rows.append({
            "parameter": r.parameter,
            "label": PARAMETER_LABELS.get(r.parameter, r.parameter),
            "position": r.position,
            "position_label": POSITION_LABELS.get(r.position, ""),
            "value": r.value,
            "unit": r.unit,
            "recorded_at": r.recorded_at,
        })
    return rows


def _session_verdict(session, critical_points):
    if session is None:
        return None
    if session.status == TestSession.Status.REJECTED:
        key = "rejected"
    else:
        severities = {cp["severity"] for cp in critical_points}
        if "critical" in severities:
            key = "critical"
        elif "warning" in severities:
            key = "warning"
        else:
            key = "ok"
    badge, title, text = VERDICTS[key]
    return {
        "key": key,
        "badge": badge,
        "title": title,
        "text": text,
        "critical_count": sum(1 for cp in critical_points if cp["severity"] == "critical"),
        "warning_count": sum(1 for cp in critical_points if cp["severity"] == "warning"),
    }


def _latest_session(vehicle):
    """Останній проаналізований тест авто; якщо таких немає — останній за часом."""
    analyzed = (
        vehicle.tests.select_related("station")
        .prefetch_related("critical_points")
        .filter(status=TestSession.Status.ANALYZED)
        .order_by(*TEST_ORDER)
        .first()
    )
    if analyzed is not None:
        return analyzed
    return (
        vehicle.tests.select_related("station")
        .prefetch_related("critical_points")
        .order_by(*TEST_ORDER)
        .first()
    )


@consumer_required
@require_http_methods(["GET", "POST"])
def request_create(request):
    role = user_role(request.user)
    default_scope = (
        Consent.Scope.FULL_HISTORY if role == Role.MECHANIC else Consent.Scope.REPORT_SUMMARY
    )

    if request.method == "POST":
        form = DataRequestForm(request.POST)
        if form.is_valid():
            vin = form.cleaned_data["vin"]
            scope = form.cleaned_data["scope"]
            purpose = form.cleaned_data["purpose"]

            vehicle = Vehicle.objects.filter(vin=vin).first()
            allowed, reason = can_access(request.user, vehicle, scope)

            profile = getattr(request.user, "profile", None)
            organization = profile.organization if profile is not None else None

            data_request = DataRequest.objects.create(
                requester=request.user,
                organization=organization,
                vin_requested=vin,
                vehicle=vehicle,
                scope=scope,
                purpose=purpose,
                status=DataRequest.Status.APPROVED if allowed else DataRequest.Status.DENIED,
                denial_reason="" if allowed else reason[:200],
            )

            display_vin = _safe_vin(vin) if role == Role.INSPECTOR else vin

            if allowed:
                log_event(
                    AuditEvent.Action.DATA_REQUEST,
                    AuditEvent.Result.SUCCESS,
                    actor=request.user,
                    object_type="data_request",
                    object_id=data_request.pk,
                    details={
                        "vin": _safe_vin(vin),
                        "scope": scope,
                        "purpose": purpose,
                        "status": DataRequest.Status.APPROVED,
                    },
                )
                messages.success(
                    request,
                    f"Запит №{data_request.pk} для авто {display_vin} дозволено. "
                    f"Можете переглянути дані у списку запитів.",
                )
            else:
                log_event(
                    AuditEvent.Action.ACCESS_DENIED,
                    AuditEvent.Result.DENIED,
                    actor=request.user,
                    object_type="data_request",
                    object_id=data_request.pk,
                    details={
                        "vin": _safe_vin(vin),
                        "scope": scope,
                        "reason": reason,
                    },
                )
                messages.error(
                    request,
                    f"Запит №{data_request.pk} для авто {display_vin} відхилено: {reason}",
                )

            return redirect("exchange:request_list")
    else:
        form = DataRequestForm(initial={"scope": default_scope})

    return render(
        request,
        "exchange/request_form.html",
        {
            "form": form,
            "scope_help": {str(k): v for k, v in SCOPE_HELP.items()},
            "role": role,
        },
    )


@consumer_required
def request_list(request):
    role = user_role(request.user)
    requests_qs = (
        DataRequest.objects.filter(requester=request.user)
        .select_related("vehicle", "organization")
        .order_by("-created_at", "-pk")
    )
    items = list(requests_qs)
    for item in items:
        item.display_vin = (
            _safe_vin(item.vin_requested) if role == Role.INSPECTOR else item.vin_requested
        )

    return render(
        request,
        "exchange/request_list.html",
        {
            "requests_list": items,
            "role": role,
        },
    )


@consumer_required
def request_view(request, request_id):
    role = user_role(request.user)
    data_request = get_object_or_404(
        DataRequest.objects.select_related("vehicle", "organization", "requester"),
        pk=request_id,
    )

    if data_request.requester_id != request.user.id:
        log_event(
            AuditEvent.Action.ACCESS_DENIED,
            AuditEvent.Result.DENIED,
            actor=request.user,
            object_type="data_request",
            object_id=data_request.pk,
            details={"reason": "not_requester"},
        )
        raise PermissionDenied

    vehicle = data_request.vehicle

    if data_request.status != DataRequest.Status.APPROVED or vehicle is None:
        reason = data_request.denial_reason or "Цей запит було відхилено."
        log_event(
            AuditEvent.Action.ACCESS_DENIED,
            AuditEvent.Result.DENIED,
            actor=request.user,
            object_type="data_request",
            object_id=data_request.pk,
            details={
                "vin": _safe_vin(data_request.vin_requested),
                "scope": data_request.scope,
                "reason": reason,
            },
        )
        return render(
            request,
            "exchange/access_revoked.html",
            {
                "request_pk": data_request.pk,
                "display_vin": _safe_vin(data_request.vin_requested)
                if role == Role.INSPECTOR
                else data_request.vin_requested,
                "reason": reason,
                "revoked": False,
            },
            status=403,
        )

    # Повторна перевірка політики й активної згоди при кожному відкритті.
    allowed, reason = can_access(request.user, vehicle, data_request.scope)
    if not allowed:
        log_event(
            AuditEvent.Action.ACCESS_DENIED,
            AuditEvent.Result.DENIED,
            actor=request.user,
            object_type="data_request",
            object_id=data_request.pk,
            details={
                "vin": _safe_vin(data_request.vin_requested),
                "scope": data_request.scope,
                "reason": reason,
            },
        )
        return render(
            request,
            "exchange/access_revoked.html",
            {
                "request_pk": data_request.pk,
                "display_vin": _safe_vin(data_request.vin_requested)
                if role == Role.INSPECTOR
                else data_request.vin_requested,
                "reason": reason,
                "revoked": "відкликано" in reason.lower(),
            },
            status=403,
        )

    log_event(
        AuditEvent.Action.REPORT_VIEW,
        AuditEvent.Result.SUCCESS,
        actor=request.user,
        object_type="data_request",
        object_id=data_request.pk,
        details={
            "vehicle_id": vehicle.pk,
            "vin": _safe_vin(vehicle.vin),
            "scope": data_request.scope,
            "role": role,
        },
    )

    # 1. Інспектор: лише критичні точки, замаскований VIN, без даних власника й телеметрії.
    if role == Role.INSPECTOR:
        session = _latest_session(vehicle)
        critical_points = _format_critical_points(session)
        verdict = _session_verdict(session, critical_points)
        return render(
            request,
            "exchange/view_inspector.html",
            {
                "request_pk": data_request.pk,
                "request_purpose": data_request.purpose,
                "masked_vin": mask_vin(vehicle.vin),
                "session_started_at": session.started_at if session else None,
                "session_status_display": session.get_status_display() if session else None,
                "has_session": session is not None,
                "verdict": verdict,
                "critical_points": critical_points,
                "legal_basis": reason,
            },
        )

    consent = get_active_consent(request.user, vehicle, data_request.scope)

    # 2. Страховик: лише підсумок останнього звіту (без сирої телеметрії й без історії).
    if role == Role.INSURER:
        session = _latest_session(vehicle)
        critical_points = _format_critical_points(session)
        verdict = _session_verdict(session, critical_points)
        return render(
            request,
            "exchange/view_insurer.html",
            {
                "data_request": data_request,
                "vehicle_vin": vehicle.vin,
                "vehicle_make": vehicle.make,
                "vehicle_model": vehicle.model,
                "vehicle_year": vehicle.year,
                "consent": consent,
                "session": session,
                "verdict": verdict,
                "critical_points": critical_points,
            },
        )

    # 3. Механік СТО: повна історія тестів + сира телеметрія (або підсумок, якщо запитано report_summary).
    include_telemetry = data_request.scope == Consent.Scope.FULL_HISTORY
    if include_telemetry:
        sessions_qs = (
            vehicle.tests.select_related("station")
            .prefetch_related("critical_points", "readings")
            .order_by(*TEST_ORDER)
        )
        sessions = []
        for s in sessions_qs:
            cps = _format_critical_points(s)
            sessions.append({
                "session": s,
                "verdict": _session_verdict(s, cps),
                "critical_points": cps,
                "readings": _format_readings(s),
            })
        return render(
            request,
            "exchange/view_mechanic.html",
            {
                "data_request": data_request,
                "vehicle_vin": vehicle.vin,
                "vehicle_make": vehicle.make,
                "vehicle_model": vehicle.model,
                "vehicle_year": vehicle.year,
                "consent": consent,
                "sessions": sessions,
            },
        )

    session = _latest_session(vehicle)
    critical_points = _format_critical_points(session)
    verdict = _session_verdict(session, critical_points)
    return render(
        request,
        "exchange/view_insurer.html",
        {
            "data_request": data_request,
            "vehicle_vin": vehicle.vin,
            "vehicle_make": vehicle.make,
            "vehicle_model": vehicle.model,
            "vehicle_year": vehicle.year,
            "consent": consent,
            "session": session,
            "verdict": verdict,
            "critical_points": critical_points,
        },
    )
