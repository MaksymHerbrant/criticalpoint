"""Застосування політики зберігання даних (UC-07, KAN-46).

Таблиця термінів зберігання з паспорта проєкту:
- Сира телеметрія (TelemetryReading): 365 днів -> видалити
- Звіт і критичні точки (Vehicle із TestSession > 3 років): 3 роки -> анонімізувати (VIN -> SHA-256, owner=None, anonymized=True)
- Згоди, включно з відкликаними (Consent): 3 роки після закінчення / відкликання -> видалити
- Журнал аудиту (AuditEvent): 3 роки -> видалити
"""
import hashlib
from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from core.audit import log_event
from core.models import AuditEvent, Consent, TelemetryReading, Vehicle

TELEMETRY_RETENTION_DAYS = 365
LONG_TERM_RETENTION_DAYS = 365 * 3  # 3 роки (1095 днів)


def anonymize_vin(vin):
    """Повертає 64-символьний SHA-256 хеш VIN для анонімізації."""
    return hashlib.sha256(vin.encode("utf-8")).hexdigest()


def run_retention(*, dry_run=False, now=None):
    """Виконує (або імітує при dry_run=True) політику зберігання та повертає статистику."""
    now = now or timezone.now()
    telemetry_cutoff = now - timedelta(days=TELEMETRY_RETENTION_DAYS)
    long_term_cutoff = now - timedelta(days=LONG_TERM_RETENTION_DAYS)

    readings_qs = TelemetryReading.objects.filter(recorded_at__lt=telemetry_cutoff)
    vehicles_qs = Vehicle.objects.filter(
        anonymized=False,
        tests__started_at__lt=long_term_cutoff,
    ).distinct()
    consents_qs = Consent.objects.filter(
        Q(revoked_at__lt=long_term_cutoff) | Q(expires_at__lt=long_term_cutoff)
    )
    audit_qs = AuditEvent.objects.filter(timestamp__lt=long_term_cutoff)

    if dry_run:
        return {
            "dry_run": True,
            "telemetry_readings_deleted": readings_qs.count(),
            "vehicles_anonymized": vehicles_qs.count(),
            "consents_deleted": consents_qs.count(),
            "audit_events_deleted": audit_qs.count(),
        }

    with transaction.atomic():
        readings_deleted, _ = readings_qs.delete()

        vehicles_to_anonymize = list(vehicles_qs)
        for vehicle in vehicles_to_anonymize:
            vehicle.vin = anonymize_vin(vehicle.vin)
            vehicle.owner = None
            vehicle.anonymized = True
            vehicle.save(update_fields=["vin", "owner", "anonymized"])
        vehicles_anonymized = len(vehicles_to_anonymize)

        consents_deleted, _ = consents_qs.delete()
        audit_deleted, _ = audit_qs.delete()

        stats = {
            "dry_run": False,
            "telemetry_readings_deleted": readings_deleted,
            "vehicles_anonymized": vehicles_anonymized,
            "consents_deleted": consents_deleted,
            "audit_events_deleted": audit_deleted,
        }

        log_event(
            AuditEvent.Action.RETENTION_RUN,
            AuditEvent.Result.SUCCESS,
            actor=None,
            actor_label="system:apply_retention",
            object_type="retention_policy",
            object_id="apply_retention",
            details=stats,
        )

    return stats
