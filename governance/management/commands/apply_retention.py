"""Команда застосування політики зберігання даних CriticalPoint (UC-07, KAN-46).

Запуск:
    python manage.py apply_retention --dry-run
    python manage.py apply_retention
"""
from django.core.management.base import BaseCommand

from governance.retention import run_retention


class Command(BaseCommand):
    help = "Застосовує політику зберігання даних (видалення старої телеметрії/згод/аудиту та анонімізація авто)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Лише показати, скільки записів підпадає під політику, без змін у БД.",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        stats = run_retention(dry_run=dry_run)

        prefix = "[DRY-RUN] Буде оброблено" if dry_run else "Політику зберігання застосовано"
        self.stdout.write(
            self.style.SUCCESS(
                f"{prefix}:\n"
                f"  - Сира телеметрія (TelemetryReading) видалено: {stats['telemetry_readings_deleted']}\n"
                f"  - Автомобілів анонімізовано (VIN -> SHA-256, owner=None): {stats['vehicles_anonymized']}\n"
                f"  - Згод (Consent) видалено: {stats['consents_deleted']}\n"
                f"  - Подій аудиту (AuditEvent) видалено: {stats['audit_events_deleted']}"
            )
        )
