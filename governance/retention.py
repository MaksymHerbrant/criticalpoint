"""Політика зберігання (паспорт проєкту, FR-15, UC-07).

| Дані                         | Термін                     | Дія                                   |
|------------------------------|----------------------------|---------------------------------------|
| Сира телеметрія              | 365 днів від вимірювання   | видалити                              |
| Звіти й критичні точки авто  | 3 роки від останнього тесту| анонімізувати авто: VIN → SHA-256,    |
|                              |                            | власника прибрати                     |
| Згоди                        | 3 роки після завершення    | видалити                              |
| Журнал аудиту                | 3 роки                     | видалити                              |
"""
import hashlib
from datetime import timedelta

from django.db import transaction
from django.db.models import Max, Q
from django.utils import timezone

from core.models import AuditEvent, Consent, DataRequest, TelemetryReading, Vehicle
from core.permissions import mask_vin

TELEMETRY_DAYS = 365
REPORT_DAYS = 3 * 365
CONSENT_DAYS = 3 * 365
AUDIT_DAYS = 3 * 365


def anonymized_vin(vin):
    return hashlib.sha256(vin.encode("utf-8")).hexdigest()


def plan(now=None):
    """Що підпадає під політику зараз. Нічого не змінює."""
    now = now or timezone.now()
    telemetry = TelemetryReading.objects.filter(recorded_at__lt=now - timedelta(days=TELEMETRY_DAYS))
    vehicles = (
        Vehicle.objects.filter(anonymized=False)
        .annotate(last_test=Max("tests__started_at"))
        .filter(last_test__lt=now - timedelta(days=REPORT_DAYS))
    )
    consent_cutoff = now - timedelta(days=CONSENT_DAYS)
    consents = Consent.objects.filter(Q(revoked_at__lt=consent_cutoff) | Q(revoked_at__isnull=True, expires_at__lt=consent_cutoff))
    audit = AuditEvent.objects.filter(timestamp__lt=now - timedelta(days=AUDIT_DAYS))
    return {"telemetry": telemetry, "vehicles": vehicles, "consents": consents, "audit": audit}


def apply(dry_run=False, now=None):
    """Застосувати політику. Повертає статистику; при dry_run лише рахує."""
    targets = plan(now)
    stats = {
        "telemetry_deleted": targets["telemetry"].count(),
        "vehicles_anonymized": targets["vehicles"].count(),
        "consents_deleted": targets["consents"].count(),
        "audit_deleted": targets["audit"].count(),
    }
    if dry_run:
        return stats
    with transaction.atomic():
        targets["telemetry"].delete()
        for vehicle in list(targets["vehicles"]):
            original = vehicle.vin
            DataRequest.objects.filter(vin_requested=original).update(vin_requested=mask_vin(original))
            vehicle.vin = anonymized_vin(original)
            vehicle.owner = None
            vehicle.anonymized = True
            vehicle.save(update_fields=["vin", "owner", "anonymized"])
        targets["consents"].delete()
        # Подію про запуск пишемо після видалення старих подій, щоб вона не видалила сама себе.
        targets["audit"].delete()
    return stats
