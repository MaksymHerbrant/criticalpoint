"""Політика доступу до даних авто (матриця доступу з паспорта проєкту, FR-11, FR-12).

Тут лише чисті рішення «можна / не можна і чому», без запитів HTTP і без запису в аудит:
так політику легко тестувати, а записом подій займаються views.
"""
from typing import NamedTuple

from django.utils import timezone

from core.models import Consent, Role

FULL = Consent.Scope.FULL_HISTORY
SUMMARY = Consent.Scope.REPORT_SUMMARY

# Ролі-споживачі даних і обсяги, які кожна з них узагалі може отримати.
ROLE_SCOPES = {
    Role.MECHANIC: {FULL, SUMMARY},
    Role.INSURER: {SUMMARY},  # страховик ніколи не отримує сирої телеметрії
    Role.INSPECTOR: {FULL, SUMMARY},  # але бачить лише критичні точки з маскованим VIN
}
CONSUMER_ROLES = tuple(ROLE_SCOPES)

# Якими згодами покривається запит певного обсягу: повна історія включає підсумок.
COVERING_SCOPES = {
    SUMMARY: {SUMMARY, FULL},
    FULL: {FULL},
}


class Decision(NamedTuple):
    allowed: bool
    code: str  # машинний код причини, йде в журнал аудиту
    reason: str  # пояснення для людини (NFR-U3)
    consent: Consent | None = None


def _role(user):
    profile = getattr(user, "profile", None)
    return profile.role if profile else None


def active_consent(vehicle, organization, scope):
    """Активна згода власника для організації, що покриває обсяг; None, якщо такої немає."""
    if vehicle is None or organization is None:
        return None
    now = timezone.now()
    return (
        Consent.objects.filter(
            vehicle=vehicle,
            grantee=organization,
            scope__in=COVERING_SCOPES[scope],
            revoked_at__isnull=True,
            expires_at__gt=now,
        )
        .order_by("-expires_at")
        .first()
    )


def check_access(user, vehicle, scope):
    """Рішення за матрицею доступу. Перевірки йдуть у тому ж порядку, що й на Activity Diagram UC-04."""
    role = _role(user)
    if role not in CONSUMER_ROLES:
        return Decision(False, "role_not_consumer", "Ваша роль не передбачає запитів даних інших власників.")
    if vehicle is None:
        return Decision(False, "vehicle_not_found", "Авто з таким VIN не знайдено.")
    if vehicle.anonymized:
        return Decision(False, "vehicle_anonymized", "Дані цього авто анонімізовано за політикою зберігання.")
    if scope not in ROLE_SCOPES[role]:
        scope_label = Consent.Scope(scope).label
        role_label = Role(role).label
        return Decision(
            False,
            "scope_not_allowed",
            f"Обсяг «{scope_label}» недоступний для ролі «{role_label}».",
        )
    if role == Role.INSPECTOR:
        return Decision(True, "legal_basis", "Законна підстава: технічний контроль. Згода власника не потрібна.")

    organization = user.profile.organization
    if organization is None:
        return Decision(False, "no_organization", "Ваш обліковий запис не прив'язано до організації.")
    consent = active_consent(vehicle, organization, scope)
    if consent is None:
        return Decision(
            False,
            "no_consent",
            f"Немає активної згоди власника для «{organization.name}» на обсяг «{Consent.Scope(scope).label}».",
        )
    return Decision(True, "consent", f"Дозволено за згодою власника до {timezone.localtime(consent.expires_at):%d.%m.%Y}.", consent)


def can_access(user, vehicle, scope):
    """Форма з паспорта проєкту: (дозволено?, причина)."""
    decision = check_access(user, vehicle, scope)
    return decision.allowed, decision.reason
