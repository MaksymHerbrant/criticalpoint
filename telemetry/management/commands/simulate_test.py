import json
import urllib.error
import urllib.request

from django.core.management.base import BaseCommand, CommandError
from django.test import Client

from core.models import Organization
from telemetry.simulator import SIMULATION_PROFILES, build_simulated_payload


class Command(BaseCommand):
    help = "Генерує пакет телеметрії OBD-II та надсилає його через POST /api/v1/telemetry/."

    def add_arguments(self, parser):
        parser.add_argument(
            "--vin",
            default="WVWZZZ1JZXW000001",
            help="VIN автомобіля (17 символів).",
        )
        parser.add_argument(
            "--profile",
            choices=SIMULATION_PROFILES,
            default="healthy",
            help="Профіль симуляції: healthy, worn, broken або invalid.",
        )
        parser.add_argument(
            "--operator",
            default="operator1",
            help="Логін оператора станції (operator_username).",
        )
        parser.add_argument(
            "--station-key",
            default="",
            help="Ключ X-Station-Key (якщо не вказано, береться з першої тестової станції у БД).",
        )
        parser.add_argument(
            "--url",
            default="",
            help="Опційний базовий URL сервера (наприклад http://127.0.0.1:8000). Без нього використовується локальний Django Client.",
        )

    def handle(self, *args, **options):
        api_key = options["station_key"]
        if not api_key:
            station = Organization.objects.filter(
                kind=Organization.Kind.TEST_STATION, api_key__isnull=False
            ).first()
            if station is None:
                raise CommandError(
                    "Не знайдено жодної тестової станції з api_key. Передайте --station-key."
                )
            api_key = station.api_key

        payload = build_simulated_payload(
            vin=options["vin"],
            profile=options["profile"],
            operator_username=options["operator"],
        )
        body = json.dumps(payload).encode("utf-8")

        base_url = options["url"].rstrip("/")
        if base_url:
            req = urllib.request.Request(
                f"{base_url}/api/v1/telemetry/",
                data=body,
                headers={
                    "Content-Type": "application/json",
                    "X-Station-Key": api_key,
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req) as resp:
                    status_code = resp.status
                    resp_text = resp.read().decode("utf-8")
            except urllib.error.HTTPError as exc:
                status_code = exc.code
                resp_text = exc.read().decode("utf-8")
        else:
            client = Client()
            response = client.post(
                "/api/v1/telemetry/",
                data=body,
                content_type="application/json",
                HTTP_X_STATION_KEY=api_key,
            )
            status_code = response.status_code
            resp_text = response.content.decode("utf-8")

        self.stdout.write(f"HTTP {status_code}: {resp_text}")
