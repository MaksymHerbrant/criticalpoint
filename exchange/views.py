"""UC-04 «Запросити звіт тесту авто»: запит споживача, рішення за матрицею доступу, перегляд отриманих даних."""
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render

from core.audit import log_event
from core.models import AuditEvent, Consent, DataRequest, Role, TestSession, Vehicle
from core.permissions import mask_vin, role_required, user_role

from garage.charts import VERDICTS, parameter_label, position_label, session_verdict

from .forms import SCOPE_HELP, DataRequestForm
from .policy import CONSUMER_ROLES, check_access

consumer_required = role_required(*CONSUMER_ROLES)


def _shown_vin(role, vin):
    """Інспектор ніколи не бачить повного VIN (FR-12); у журналі аудиту VIN завжди маскований."""
    return mask_vin(vin) if role == Role.INSPECTOR else vin


def _analyzed_tests(vehicle):
    return (
        TestSession.objects.filter(vehicle=vehicle, status=TestSession.Status.ANALYZED)
        .select_related("station")
        .prefetch_related("critical_points")
        .order_by("-started_at", "-pk")
    )


def _verdict(test):
    severities = {cp.severity for cp in test.critical_points.all()}
    badge, title, text = VERDICTS[session_verdict(test.status, severities)]
    return {"badge": badge, "title": title, "text": text}


def _points(test, only_critical=False):
    points = sorted(test.critical_points.all(), key=lambda cp: (cp.severity != "critical", cp.component, cp.parameter))
    if only_critical:
        points = [cp for cp in points if cp.severity == "critical"]
    for cp in points:
        cp.parameter_label = parameter_label(cp.parameter)
        cp.position_label = position_label(cp.position)
    return points


@consumer_required
def request_new(request):
    role = user_role(request.user)
    form = DataRequestForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        vin = form.cleaned_data["vin"]
        scope = form.cleaned_data["scope"]
        purpose = form.cleaned_data["purpose"]
        vehicle = Vehicle.objects.filter(vin=vin).first()
        decision = check_access(request.user, vehicle, scope)
        data_request = DataRequest.objects.create(
            requester=request.user,
            organization=request.user.profile.organization,
            vin_requested=_shown_vin(role, vin),
            vehicle=vehicle if decision.allowed else None,
            scope=scope,
            purpose=purpose,
            status=DataRequest.Status.APPROVED if decision.allowed else DataRequest.Status.DENIED,
            denial_reason="" if decision.allowed else decision.reason,
        )
        details = {"vin": mask_vin(vin), "scope": scope, "purpose": purpose, "reason": decision.code}
        if decision.allowed:
            if decision.consent:
                details["consent_id"] = decision.consent.pk
            log_event(AuditEvent.Action.DATA_REQUEST, AuditEvent.Result.SUCCESS, actor=request.user,
                      object_type="data_request", object_id=data_request.pk, details=details)
            messages.success(request, f"Запит №{data_request.pk} дозволено. {decision.reason}")
            return redirect("exchange:view", request_id=data_request.pk)
        log_event(AuditEvent.Action.ACCESS_DENIED, AuditEvent.Result.DENIED, actor=request.user,
                  object_type="data_request", object_id=data_request.pk, details=details)
        messages.error(request, f"Запит №{data_request.pk} відхилено. {decision.reason}")
        return redirect("exchange:requests")
    return render(request, "exchange/request_form.html", {
        "form": form,
        "scope_help": SCOPE_HELP,
        "role": role,
    })


@consumer_required
def request_list(request):
    data_requests = DataRequest.objects.filter(requester=request.user).order_by("-created_at", "-pk")
    return render(request, "exchange/request_list.html", {"data_requests": data_requests})


@consumer_required
def view_data(request, request_id):
    role = user_role(request.user)
    data_request = get_object_or_404(DataRequest, pk=request_id)
    if data_request.requester_id != request.user.id:
        log_event(AuditEvent.Action.ACCESS_DENIED, AuditEvent.Result.DENIED, actor=request.user,
                  object_type="data_request", object_id=data_request.pk, details={"reason": "not_requester"})
        raise PermissionDenied

    context = {"data_request": data_request, "role": role}
    if data_request.status != DataRequest.Status.APPROVED:
        return render(request, "exchange/view.html", {**context, "denied_reason": data_request.denial_reason})

    # Згоду перевіряємо при кожному відкритті, а не лише при створенні запиту (NFR-X5).
    vehicle = data_request.vehicle
    decision = check_access(request.user, vehicle, data_request.scope)
    if not decision.allowed:
        log_event(AuditEvent.Action.ACCESS_DENIED, AuditEvent.Result.DENIED, actor=request.user,
                  object_type="data_request", object_id=data_request.pk,
                  details={"vin": mask_vin(vehicle.vin) if vehicle else "", "reason": decision.code, "stage": "reopen"})
        return render(request, "exchange/view.html", {
            **context,
            "denied_reason": f"Доступ припинено. {decision.reason} Ймовірно, власник відкликав згоду або минув її строк.",
        })

    tests = list(_analyzed_tests(vehicle))
    if role == Role.INSPECTOR:
        mode = "inspector"
        shown_tests = tests[:1]
    elif data_request.scope == Consent.Scope.FULL_HISTORY and role == Role.MECHANIC:
        mode = "full"
        shown_tests = tests
    else:
        mode = "summary"
        shown_tests = tests[:1]

    for test in shown_tests:
        test.verdict = _verdict(test)
        test.points = _points(test, only_critical=(mode == "inspector"))
        if mode == "full":
            readings = list(test.readings.order_by("parameter", "position", "recorded_at"))
            for r in readings:
                r.parameter_label = parameter_label(r.parameter)
                r.position_label = position_label(r.position)
            test.reading_rows = readings

    log_event(AuditEvent.Action.REPORT_VIEW, AuditEvent.Result.SUCCESS, actor=request.user,
              object_type="data_request", object_id=data_request.pk,
              details={"vin": mask_vin(vehicle.vin), "scope": data_request.scope, "mode": mode,
                       "tests_shown": [t.pk for t in shown_tests]})
    return render(request, "exchange/view.html", {
        **context,
        "mode": mode,
        "vehicle": vehicle,
        "vin_shown": _shown_vin(role, vehicle.vin),
        "tests": shown_tests,
        "decision": decision,
    })
