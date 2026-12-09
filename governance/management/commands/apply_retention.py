"""UC-07 «Застосувати політику зберігання».

    python manage.py apply_retention --dry-run   # лише показати, що буде змінено
    python manage.py apply_retention             # застосувати
"""
from django.core.management.base import BaseCommand

from core.audit import log_event
from core.models import AuditEvent
from governance import retention

LABELS = {
    "telemetry_deleted": "показників телеметрії старших за 365 днів — видалити",
    "vehicles_anonymized": "авто зі звітами старшими за 3 роки — анонімізувати",
    "consents_deleted": "згод, що завершилися понад 3 роки тому — видалити",
    "audit_deleted": "подій аудиту старших за 3 роки — видалити",
}


class Command(BaseCommand):
    help = "Застосовує політику зберігання: видаляє стару телеметрію, згоди й аудит, анонімізує старі звіти."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Лише порахувати, нічого не змінювати.")

    def handle(self, *args, dry_run=False, **options):
        stats = retention.apply(dry_run=dry_run)
        header = "Пробний запуск (нічого не змінено):" if dry_run else "Політику зберігання застосовано:"
        self.stdout.write(header)
        for key, label in LABELS.items():
            self.stdout.write(f"  {stats[key]:>6}  {label}")
        if not dry_run:
            log_event(
                AuditEvent.Action.RETENTION_RUN,
                AuditEvent.Result.SUCCESS,
                actor_label="apply_retention",
                object_type="retention",
                details=stats,
            )
            self.stdout.write(self.style.SUCCESS("Подію retention_run записано в журнал аудиту."))
