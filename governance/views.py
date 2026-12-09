"""Сторінка журналу аудиту та експорт CSV для DG-адміністратора (UC-06, KAN-45)."""
import csv
import json
from datetime import date, datetime, time

from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone

from core.models import AuditEvent, Role
from core.permissions import role_required

dg_admin_required = role_required(Role.DG_ADMIN)

PAGE_SIZE = 25


def _parse_date(raw_value):
    if not raw_value:
        return None
    try:
        return date.fromisoformat(raw_value.strip())
    except ValueError:
        return None


def _filter_events(params):
    """Застосовує фільтри до AuditEvent і повертає (queryset, active_filters)."""
    qs = AuditEvent.objects.select_related("actor").order_by("-timestamp", "-pk")

    action = (params.get("action") or "").strip()
    result = (params.get("result") or "").strip()
    actor_query = (params.get("actor") or params.get("user") or "").strip()
    date_from_raw = (params.get("date_from") or "").strip()
    date_to_raw = (params.get("date_to") or "").strip()

    valid_actions = {choice[0] for choice in AuditEvent.Action.choices}
    valid_results = {choice[0] for choice in AuditEvent.Result.choices}

    if action in valid_actions:
        qs = qs.filter(action=action)
    else:
        action = ""

    if result in valid_results:
        qs = qs.filter(result=result)
    else:
        result = ""

    if actor_query:
        qs = qs.filter(
            Q(actor_label__icontains=actor_query)
            | Q(actor__username__icontains=actor_query)
        )

    tz = timezone.get_current_timezone()
    date_from = _parse_date(date_from_raw)
    if date_from is not None:
        start_dt = timezone.make_aware(datetime.combine(date_from, time.min), tz)
        qs = qs.filter(timestamp__gte=start_dt)
        date_from_str = date_from.isoformat()
    else:
        date_from_str = ""

    date_to = _parse_date(date_to_raw)
    if date_to is not None:
        end_dt = timezone.make_aware(datetime.combine(date_to, time.max), tz)
        qs = qs.filter(timestamp__lte=end_dt)
        date_to_str = date_to.isoformat()
    else:
        date_to_str = ""

    filters = {
        "action": action,
        "result": result,
        "actor": actor_query,
        "date_from": date_from_str,
        "date_to": date_to_str,
    }
    return qs, filters


def _build_csv_response(queryset):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="criticalpoint_audit.csv"'
    # Одинарний UTF-8 BOM для коректного відображення кирилиці в Excel.
    response.write("\ufeff")

    writer = csv.writer(response)
    writer.writerow([
        "Час",
        "Користувач",
        "Роль",
        "Дія",
        "Тип об'єкта",
        "ID об'єкта",
        "Результат",
        "Деталі",
    ])
    for ev in queryset:
        local_ts = timezone.localtime(ev.timestamp).strftime("%Y-%m-%d %H:%M:%S")
        details_str = json.dumps(ev.details, ensure_ascii=False) if ev.details else ""
        writer.writerow([
            local_ts,
            ev.actor_label,
            ev.actor_role,
            ev.action,
            ev.object_type,
            ev.object_id,
            ev.result,
            details_str,
        ])
    return response


@dg_admin_required
def audit_list(request):
    qs, filters = _filter_events(request.GET)

    if request.GET.get("export") == "csv":
        return _build_csv_response(qs)

    paginator = Paginator(qs, PAGE_SIZE)
    page_obj = paginator.get_page(request.GET.get("page"))

    for ev in page_obj.object_list:
        ev.details_text = json.dumps(ev.details, ensure_ascii=False) if ev.details else "—"

    query_params = request.GET.copy()
    query_params.pop("page", None)
    query_params.pop("export", None)
    base_query = query_params.urlencode()

    return render(
        request,
        "governance/audit_list.html",
        {
            "page_obj": page_obj,
            "total_count": paginator.count,
            "filters": filters,
            "action_choices": AuditEvent.Action.choices,
            "result_choices": AuditEvent.Result.choices,
            "base_query": base_query,
        },
    )


@dg_admin_required
def audit_export_csv(request):
    qs, _ = _filter_events(request.GET)
    return _build_csv_response(qs)
