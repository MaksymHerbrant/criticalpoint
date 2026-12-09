"""Політика доступу керованого обміну даними (матриця доступу з паспорта проєкту, KAN-44).

Єдина точка ухвалення рішень щодо доступу споживачів до даних автомобіля:
    can_access(user, vehicle, scope) -> (bool, reason)
"""
from django.utils import timezone

from core.models import Consent, Role
from core.permissions import user_role

VALID_SCOPES = {Consent.Scope.REPORT_SUMMARY, Consent.Scope.FULL_HISTORY}


def _diagnose_missing_consent(vehicle, organization, required_scopes, now):
    """Повертає зрозумілу причину відсутності активної згоди (відкликана / прострочена / відсутня)."""
    matching = Consent.objects.filter(
        vehicle=vehicle,
        grantee=organization,
        scope__in=required_scopes,
    )
    if matching.filter(revoked_at__isnull=False).exists():
        return "Немає активної згоди власника: згоду відкликано."
    if matching.filter(revoked_at__isnull=True, expires_at__lte=now).exists():
        return "Немає активної згоди власника: термін дії згоди минув."

    # Якщо організація має активну згоду меншого обсягу, вказуємо на недостатній обсяг.
    if (
        Consent.Scope.FULL_HISTORY in required_scopes
        and Consent.Scope.REPORT_SUMMARY not in required_scopes
        and Consent.objects.filter(
            vehicle=vehicle,
            grantee=organization,
            scope=Consent.Scope.REPORT_SUMMARY,
            revoked_at__isnull=True,
            expires_at__gt=now,
        ).exists()
    ):
        return "Немає активної згоди власника на повну історію тестів і телеметрію."

    return "Немає активної згоди власника для вашої організації."


def get_active_consent(user, vehicle, scope):
    """Повертає активну згоду Consent для користувача та авто за запитаним обсягом або None."""
    if user is None or not user.is_authenticated or vehicle is None:
        return None
    profile = getattr(user, "profile", None)
    if profile is None or profile.organization is None:
        return None

    role = profile.role
    now = timezone.now()

    if role == Role.MECHANIC:
        if scope == Consent.Scope.FULL_HISTORY:
            required_scopes = (Consent.Scope.FULL_HISTORY,)
        elif scope == Consent.Scope.REPORT_SUMMARY:
            required_scopes = (Consent.Scope.FULL_HISTORY, Consent.Scope.REPORT_SUMMARY)
        else:
            return None
    elif role == Role.INSURER:
        if scope != Consent.Scope.REPORT_SUMMARY:
            return None
        required_scopes = (Consent.Scope.REPORT_SUMMARY, Consent.Scope.FULL_HISTORY)
    else:
        return None

    return (
        Consent.objects.filter(
            vehicle=vehicle,
            grantee=profile.organization,
            scope__in=required_scopes,
            revoked_at__isnull=True,
            expires_at__gt=now,
        )
        .order_by("-expires_at")
        .first()
    )


def can_access(user, vehicle, scope):
    """Перевіряє право доступу user до vehicle в обсязі scope за матрицею доступу паспорта.

    Повертає кортеж ``(allowed: bool, reason: str)``.
    """
    role = user_role(user)
    if not role:
        return False, "Користувач не автентифікований або не має ролі в системі."

    if vehicle is None:
        return False, "Авто з таким VIN не знайдено."

    if vehicle.anonymized:
        return False, "Дані цього автомобіля анонімізовано згідно з політикою зберігання."

    if role == Role.OWNER:
        if vehicle.owner_id == user.id:
            return True, "Доступ власника до власного автомобіля."
        return False, "Автомобіль належить іншому власнику."

    profile = getattr(user, "profile", None)
    organization = profile.organization if profile is not None else None

    if role == Role.STATION_OPERATOR:
        if organization is None:
            return False, "Для оператора не призначено тестову станцію."
        if vehicle.tests.filter(station=organization).exists():
            return True, "Доступ тестової станції до тестів власного проведення."
        return False, "Немає тестів цього авто, проведених вашою станцією."

    if role == Role.INSPECTOR:
        return True, "Законна підстава: технічний контроль (згода власника не потрібна)."

    if role == Role.INSURER:
        if scope != Consent.Scope.REPORT_SUMMARY:
            return False, "Обсяг «Повна історія тестів і телеметрія» недоступний для ролі страховика."
        if organization is None:
            return False, "Для вашого профілю не вказано організацію."
        now = timezone.now()
        required_scopes = (Consent.Scope.REPORT_SUMMARY, Consent.Scope.FULL_HISTORY)
        has_consent = Consent.objects.filter(
            vehicle=vehicle,
            grantee=organization,
            scope__in=required_scopes,
            revoked_at__isnull=True,
            expires_at__gt=now,
        ).exists()
        if has_consent:
            return True, "Дозволено за активною згодою власника (підсумок звіту)."
        return False, _diagnose_missing_consent(vehicle, organization, required_scopes, now)

    if role == Role.MECHANIC:
        if scope not in VALID_SCOPES:
            return False, "Некоректний обсяг запиту даних."
        if organization is None:
            return False, "Для вашого профілю не вказано організацію."
        now = timezone.now()
        if scope == Consent.Scope.FULL_HISTORY:
            required_scopes = (Consent.Scope.FULL_HISTORY,)
        else:
            required_scopes = (Consent.Scope.FULL_HISTORY, Consent.Scope.REPORT_SUMMARY)
        has_consent = Consent.objects.filter(
            vehicle=vehicle,
            grantee=organization,
            scope__in=required_scopes,
            revoked_at__isnull=True,
            expires_at__gt=now,
        ).exists()
        if has_consent:
            return True, "Дозволено за активною згодою власника."
        return False, _diagnose_missing_consent(vehicle, organization, required_scopes, now)

    if role == Role.DG_ADMIN:
        return False, "Роль DG-адміністратора не має доступу до діагностичних даних авто."

    return False, "Невідома роль користувача."
