"""Сторінки власника авто: UC-03 «Переглянути звіт тесту свого авто» і UC-05 «Надати або відкликати згоду»."""
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from core.audit import log_event
from core.models import AuditEvent, Consent, Role, TestSession, Vehicle
from core.permissions import mask_vin, role_required

from .charts import VERDICTS, build_report_data, parameter_label, position_label, session_verdict
from .forms import SCOPE_HELP, ConsentForm

owner_required = role_required(Role.OWNER)

# Найновіші тести першими; pk розрізняє тести з однаковим started_at.
TEST_ORDER = ("-started_at", "-pk")


def _deny(request, object_type, object_id, reason, **details):
    """Відмова власнику в доступі до чужих даних: 403 + запис access_denied."""
    log_event(
        AuditEvent.Action.ACCESS_DENIED,
        AuditEvent.Result.DENIED,
        actor=request.user,
        object_type=object_type,
        object_id=object_id,
        details={"reason": reason, **details},
    )
    raise PermissionDenied


def _owned_vehicle(request, vin):
    """Авто поточного власника. Чуже чи неіснуюче — однакова відмова, щоб не розкривати, які VIN є в системі."""
    vehicle = Vehicle.objects.filter(vin=vin).first()
    if vehicle is None or vehicle.owner_id != request.user.id:
        _deny(
            request,
            "vehicle",
            vehicle.pk if vehicle else "",
            "not_owner" if vehicle else "not_found",
            vin=mask_vin(vin),
        )
    return vehicle


def _with_counts(sessions):
    return sessions.annotate(
        critical_count=Count("critical_points", filter=Q(critical_points__severity="critical")),
        warning_count=Count("critical_points", filter=Q(critical_points__severity="warning")),
    )


def _verdict_for(session):
    severities = set()
    if getattr(session, "critical_count", 0):
        severities.add("critical")
    if getattr(session, "warning_count", 0):
        severities.add("warning")
    badge, title, _ = VERDICTS[session_verdict(session.status, severities)]
    return {"badge": badge, "title": title}


@owner_required
def vehicle_list(request):
    vehicles = list(request.user.vehicles.order_by("make", "model"))
    for vehicle in vehicles:
        last = _with_counts(vehicle.tests.order_by(*TEST_ORDER)).first()
        vehicle.last_test = last
        vehicle.last_verdict = _verdict_for(last) if last else None
        vehicle.active_consents = sum(1 for c in vehicle.consents.all() if c.is_active())
    return render(request, "garage/vehicle_list.html", {"vehicles": vehicles})


@owner_required
def vehicle_detail(request, vin):
    vehicle = _owned_vehicle(request, vin)
    tests = list(_with_counts(vehicle.tests.select_related("station").order_by(*TEST_ORDER)))
    for test in tests:
        test.verdict = _verdict_for(test)
    active_consents = [c for c in vehicle.consents.select_related("grantee") if c.is_active()]
    return render(request, "garage/vehicle_detail.html", {
        "vehicle": vehicle,
        "tests": tests,
        "active_consents": active_consents,
    })


@owner_required
def report(request, session_id):
    session = (
        TestSession.objects.select_related("vehicle", "station")
        .filter(pk=session_id)
        .first()
    )
    if session is None or session.vehicle.owner_id != request.user.id:
        _deny(request, "test_session", session_id, "not_owner" if session else "not_found")

    critical_points = sorted(
        session.critical_points.all(),
        key=lambda cp: (cp.severity != "critical", cp.component, cp.parameter, cp.position),
    )
    for cp in critical_points:
        # value=None — це код DTC, а не показник датчика.
        cp.label = parameter_label(cp.parameter) if cp.value is not None else f"Код несправності {cp.parameter}"
        cp.position_label = position_label(cp.position)

    groups = build_report_data(
        list(session.readings.values("parameter", "position", "value", "unit")),
        [{"parameter": cp.parameter, "position": cp.position, "severity": cp.severity} for cp in critical_points],
    )
    severities = {cp.severity for cp in critical_points}
    verdict_key = session_verdict(session.status, severities)
    badge, title, text = VERDICTS[verdict_key]

    log_event(
        AuditEvent.Action.REPORT_VIEW,
        AuditEvent.Result.SUCCESS,
        actor=request.user,
        object_type="test_session",
        object_id=session.pk,
        details={"vehicle_id": session.vehicle_id, "scope": "owner"},
    )
    return render(request, "garage/report.html", {
        "session": session,
        "vehicle": session.vehicle,
        "verdict": {"key": verdict_key, "badge": badge, "title": title, "text": text},
        "critical_points": critical_points,
        "critical_count": sum(1 for cp in critical_points if cp.severity == "critical"),
        "warning_count": sum(1 for cp in critical_points if cp.severity == "warning"),
        "groups": groups,
    })


def _consent_rows(vehicle):
    now = timezone.now()
    active, inactive = [], []
    for consent in vehicle.consents.select_related("grantee").order_by("-granted_at"):
        if consent.revoked_at:
            consent.state = ("", "Відкликано")
            inactive.append(consent)
        elif consent.expires_at <= now:
            consent.state = ("", "Термін минув")
            inactive.append(consent)
        else:
            consent.state = ("ok", "Активна")
            active.append(consent)
    return active, inactive


@owner_required
@require_http_methods(["GET", "POST"])
def consents(request, vin):
    vehicle = _owned_vehicle(request, vin)
    form = ConsentForm(vehicle=vehicle, initial={"scope": Consent.Scope.REPORT_SUMMARY})

    if request.method == "POST":
        action = request.POST.get("action")
        if action == "revoke":
            return _revoke(request, vehicle)
        if action != "grant":
            return redirect("garage:consents", vin=vehicle.vin)

        form = ConsentForm(request.POST, vehicle=vehicle)
        if form.is_valid():
            consent = Consent.objects.create(
                vehicle=vehicle,
                grantee=form.cleaned_data["grantee"],
                scope=form.cleaned_data["scope"],
                purpose=form.cleaned_data["purpose"],
                expires_at=form.expires_at(),
            )
            log_event(
                AuditEvent.Action.CONSENT_GRANT,
                AuditEvent.Result.SUCCESS,
                actor=request.user,
                object_type="consent",
                object_id=consent.pk,
                details={
                    "vehicle_id": vehicle.pk,
                    "grantee": consent.grantee.name,
                    "scope": consent.scope,
                    "expires_at": consent.expires_at.isoformat(),
                },
            )
            messages.success(
                request,
                f"Згоду надано: {consent.grantee.name} отримує «{consent.get_scope_display()}» "
                f"до {timezone.localtime(consent.expires_at):%d.%m.%Y}.",
            )
            return redirect("garage:consents", vin=vehicle.vin)

    active, inactive = _consent_rows(vehicle)
    return render(request, "garage/consents.html", {
        "vehicle": vehicle,
        "form": form,
        "scope_help": {str(k): v for k, v in SCOPE_HELP.items()},
        "active_consents": active,
        "inactive_consents": inactive,
    })


def _revoke(request, vehicle):
    consent = vehicle.consents.select_related("grantee").filter(pk=request.POST.get("consent_id") or 0).first()
    if consent is None:
        raise Http404("Згоду не знайдено.")
    if not consent.is_active():
        messages.info(request, f"Згода для {consent.grantee.name} уже не діє.")
        return redirect("garage:consents", vin=vehicle.vin)

    consent.revoked_at = timezone.now()
    consent.save(update_fields=["revoked_at"])
    log_event(
        AuditEvent.Action.CONSENT_REVOKE,
        AuditEvent.Result.SUCCESS,
        actor=request.user,
        object_type="consent",
        object_id=consent.pk,
        details={"vehicle_id": vehicle.pk, "grantee": consent.grantee.name, "scope": consent.scope},
    )
    messages.success(
        request,
        f"Згоду відкликано. {consent.grantee.name} більше не отримає даних про {vehicle.make} {vehicle.model}.",
    )
    return redirect("garage:consents", vin=vehicle.vin)
