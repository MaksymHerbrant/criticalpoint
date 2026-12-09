"""UC-06 «Переглянути журнал аудиту» (FR-14, FR-16)."""
import csv
import json
import re
from datetime import datetime, time
from urllib.parse import urlencode

from django.core.paginator import Paginator
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone

from core.models import AuditEvent, Role
from core.permissions import mask_vin, role_required

dg_required = role_required(Role.DG_ADMIN)

PAGE_SIZE = 50
VIN_IN_TEXT = re.compile(r"\b[A-HJ-NPR-Z0-9]{17}\b")


def _mask_vins(value):
    """Журнал не показує повних VIN навіть адміністратору (мінімізація даних, TC-06-04)."""
    return VIN_IN_TEXT.sub(lambda m: mask_vin(m.group(0)), value)


def details_text(event):
    if not event.details:
        return ""
    text = json.dumps(event.details, ensure_ascii=False, sort_keys=True)
    return _mask_vins(text)


def _parse_date(raw):
    try:
        return datetime.strptime(raw, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def filtered_events(params):
    events = AuditEvent.objects.select_related("actor").order_by("-timestamp", "-pk")
    action = params.get("action", "")
    result = params.get("result", "")
    user = params.get("user", "").strip()
    date_from = _parse_date(params.get("from"))
    date_to = _parse_date(params.get("to"))
    tz = timezone.get_current_timezone()
    if action in AuditEvent.Action.values:
        events = events.filter(action=action)
    if result in AuditEvent.Result.values:
        events = events.filter(result=result)
    if user:
        events = events.filter(actor_label__icontains=user)
    if date_from:
        events = events.filter(timestamp__gte=timezone.make_aware(datetime.combine(date_from, time.min), tz))
    if date_to:
        events = events.filter(timestamp__lte=timezone.make_aware(datetime.combine(date_to, time.max), tz))
    filters = {"action": action, "result": result, "user": user,
               "from": date_from.isoformat() if date_from else "", "to": date_to.isoformat() if date_to else ""}
    return events, filters


def _csv_response(events):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="audit_log.csv"'
    response.write("﻿")  # BOM: Excel правильно читає кирилицю
    writer = csv.writer(response)
    writer.writerow(["Час", "Користувач", "Роль", "Дія", "Об'єкт", "Результат", "Деталі"])
    for e in events.iterator():
        writer.writerow([
            timezone.localtime(e.timestamp).strftime("%d.%m.%Y %H:%M:%S"),
            e.actor_label,
            Role(e.actor_role).label if e.actor_role in Role.values else e.actor_role,
            e.get_action_display(),
            f"{e.object_type} {e.object_id}".strip(),
            e.get_result_display(),
            details_text(e),
        ])
    return response


@dg_required
def audit_log(request):
    events, filters = filtered_events(request.GET)
    if request.GET.get("format") == "csv":
        return _csv_response(events)
    page = Paginator(events, PAGE_SIZE).get_page(request.GET.get("page"))
    for e in page.object_list:
        e.details_text = details_text(e)
        e.role_label = Role(e.actor_role).label if e.actor_role in Role.values else e.actor_role
    query = urlencode({k: v for k, v in filters.items() if v})
    return render(request, "governance/audit_log.html", {
        "page": page,
        "filters": filters,
        "query": query,
        "actions": AuditEvent.Action.choices,
        "results": AuditEvent.Result.choices,
        "total": page.paginator.count,
    })
