"""Демо-дані для прототипу CriticalPoint (паспорт проєкту, розділ «Демо-користувачі»).

Запуск:  python manage.py seed_demo
Команду можна запускати повторно: вона оновлює наявні записи, а не дублює їх.
Тести авто (TestSession) тут не створюються — для цього є `simulate_test` у застосунку telemetry.
"""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from core.models import Consent, Organization, Profile, Role, Vehicle

DEMO_PASSWORD = "demo12345"  # лише для прототипу

ORGS = {
    "station": ("Тестова станція «ТехТест Львів»", Organization.Kind.TEST_STATION, "station-demo-key-1"),
    "service": ("СТО «АвтоМайстер»", Organization.Kind.SERVICE, None),
    "insurer": ("Страхова компанія «Гарант»", Organization.Kind.INSURER, None),
    "regulator": ("Державна інспекція техконтролю", Organization.Kind.REGULATOR, None),
}

USERS = [
    # username, ім'я, прізвище, роль, організація
    ("owner1", "Олена", "Коваль", Role.OWNER, None),
    ("owner2", "Андрій", "Мельник", Role.OWNER, None),
    ("operator1", "Ігор", "Савчук", Role.STATION_OPERATOR, "station"),
    ("mechanic1", "Василь", "Гнатюк", Role.MECHANIC, "service"),
    ("insurer1", "Ірина", "Бойко", Role.INSURER, "insurer"),
    ("inspector1", "Тарас", "Лисенко", Role.INSPECTOR, "regulator"),
    ("dgadmin1", "Наталія", "Шевчук", Role.DG_ADMIN, None),
]

VEHICLES = [
    # VIN (17 символів, без I/O/Q), марка, модель, рік, власник
    ("WVWZZZ1JZXW000001", "Volkswagen", "Golf", 2016, "owner1"),
    ("VF1RFB00X56123456", "Renault", "Megane", 2018, "owner1"),
    ("JTDKB20U093123456", "Toyota", "Prius", 2012, "owner2"),
    ("WBA3A5C51DF123456", "BMW", "320i", 2014, "owner2"),
]


class Command(BaseCommand):
    help = "Створює або оновлює демо-організації, користувачів, авто та згоди."

    @transaction.atomic
    def handle(self, *args, **options):
        User = get_user_model()
        now = timezone.now()

        orgs = {}
        for key, (name, kind, api_key) in ORGS.items():
            org, _ = Organization.objects.update_or_create(name=name, defaults={"kind": kind, "api_key": api_key})
            orgs[key] = org

        users = {}
        for username, first, last, role, org_key in USERS:
            user, _ = User.objects.get_or_create(username=username)
            user.first_name, user.last_name = first, last
            user.email = f"{username}@example.com"
            user.set_password(DEMO_PASSWORD)
            user.save()
            Profile.objects.update_or_create(
                user=user, defaults={"role": role, "organization": orgs.get(org_key)}
            )
            users[username] = user

        vehicles = {}
        for vin, make, model, year, owner in VEHICLES:
            vehicle, _ = Vehicle.objects.update_or_create(
                vin=vin, defaults={"make": make, "model": model, "year": year, "owner": users[owner]}
            )
            vehicles[vin] = vehicle

        golf = vehicles["WVWZZZ1JZXW000001"]
        prius = vehicles["JTDKB20U093123456"]
        consents = [
            # авто, отримувач, обсяг, мета, відкликана?
            (golf, orgs["service"], Consent.Scope.FULL_HISTORY, "Планове ТО та ремонт гальм", False),
            (golf, orgs["insurer"], Consent.Scope.REPORT_SUMMARY, "Оформлення поліса КАСКО", False),
            (prius, orgs["service"], Consent.Scope.FULL_HISTORY, "Діагностика гібридної системи", True),
        ]
        for vehicle, grantee, scope, purpose, revoked in consents:
            Consent.objects.update_or_create(
                vehicle=vehicle,
                grantee=grantee,
                scope=scope,
                defaults={
                    "purpose": purpose,
                    "expires_at": now + timedelta(days=365),
                    "revoked_at": now - timedelta(days=1) if revoked else None,
                },
            )

        if options["verbosity"] > 0:
            self.stdout.write(self.style.SUCCESS(
                f"Готово: {len(orgs)} організації, {len(users)} користувачів, "
                f"{len(vehicles)} авто, {len(consents)} згоди. Пароль для всіх: {DEMO_PASSWORD}"
            ))
