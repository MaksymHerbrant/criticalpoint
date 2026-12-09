"""Тести модуля управління даними governance/ (KAN-45, KAN-46, UC-06, UC-07)."""
import csv
import hashlib
import io
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.audit import log_event
from core.models import (
    AuditEvent,
    Consent,
    CriticalPoint,
    Organization,
    Profile,
    Role,
    TelemetryReading,
    TestSession,
    Vehicle,
)
from governance.retention import run_retention

User = get_user_model()
PASSWORD = "test-password-123"


def _create_user(username, role, organization=None):
    user = User.objects.create_user(username=username, password=PASSWORD)
    Profile.objects.create(user=user, role=role, organization=organization)
    return user


class AuditViewTests(TestCase):
    def setUp(self):
        self.service = Organization.objects.create(name="СТО «АвтоМайстер»", kind=Organization.Kind.SERVICE)
        self.dg_admin = _create_user("dgadmin1", Role.DG_ADMIN)
        self.mechanic = _create_user("mechanic1", Role.MECHANIC, self.service)
        self.owner = _create_user("owner1", Role.OWNER)

        self.ev1 = log_event(
            AuditEvent.Action.LOGIN,
            AuditEvent.Result.SUCCESS,
            actor=self.mechanic,
            object_type="user",
            object_id=self.mechanic.pk,
        )
        self.ev2 = log_event(
            AuditEvent.Action.ACCESS_DENIED,
            AuditEvent.Result.DENIED,
            actor=self.mechanic,
            object_type="data_request",
            object_id="42",
            details={"reason": "Немає активної згоди власника"},
        )
        self.ev3 = log_event(
            AuditEvent.Action.TELEMETRY_UPLOAD,
            AuditEvent.Result.SUCCESS,
            actor=None,
            actor_label="Тестова станція «ТехТест Львів»",
            object_type="test_session",
            object_id="7",
        )
        # Зсуваємо дату першої події на 10 днів назад для тесту фільтра дат.
        old_ts = timezone.now() - timedelta(days=10)
        AuditEvent.objects.filter(pk=self.ev1.pk).update(timestamp=old_ts)

    def test_non_dg_admin_forbidden(self):
        for user in (self.mechanic, self.owner):
            self.client.force_login(user)
            resp = self.client.get(reverse("governance:audit_list"))
            self.assertEqual(resp.status_code, 403)
            last = AuditEvent.objects.order_by("-pk").first()
            self.assertEqual(last.action, AuditEvent.Action.ACCESS_DENIED)
            self.assertEqual(last.actor, user)

    def test_dg_admin_sees_events_and_filters(self):
        self.client.force_login(self.dg_admin)
        url = reverse("governance:audit_list")

        # 3 тестові події + 1 подія login від force_login (сигнал accounts/signals.py).
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context["total_count"], 4)

        # Фільтр за дією.
        resp_action = self.client.get(url, {"action": AuditEvent.Action.ACCESS_DENIED})
        self.assertEqual(resp_action.context["total_count"], 1)
        self.assertEqual(resp_action.context["page_obj"][0].pk, self.ev2.pk)

        # Фільтр за результатом.
        resp_res = self.client.get(url, {"result": AuditEvent.Result.DENIED})
        self.assertEqual(resp_res.context["total_count"], 1)

        # Фільтр за користувачем / станцією.
        resp_actor = self.client.get(url, {"actor": "ТехТест"})
        self.assertEqual(resp_actor.context["total_count"], 1)
        self.assertEqual(resp_actor.context["page_obj"][0].pk, self.ev3.pk)

        # Фільтр за датою (сьогодні): ev2, ev3 + подія login для dg_admin.
        today = timezone.localdate().isoformat()
        resp_today = self.client.get(url, {"date_from": today, "date_to": today})
        self.assertEqual(resp_today.context["total_count"], 3)

        # Комбінація фільтрів.
        resp_combo = self.client.get(
            url,
            {
                "action": AuditEvent.Action.ACCESS_DENIED,
                "result": AuditEvent.Result.DENIED,
                "actor": "mechanic1",
                "date_from": today,
                "date_to": today,
            },
        )
        self.assertEqual(resp_combo.context["total_count"], 1)

    def test_pagination(self):
        for i in range(30):
            log_event(
                AuditEvent.Action.REPORT_VIEW,
                AuditEvent.Result.SUCCESS,
                actor=self.owner,
                object_type="test_session",
                object_id=str(i),
            )
        self.client.force_login(self.dg_admin)
        resp_p1 = self.client.get(reverse("governance:audit_list"))
        resp_p2 = self.client.get(reverse("governance:audit_list"), {"page": 2})
        # 3 базові + 30 нових + 1 login = 34 події -> 25 на стор. 1 і 9 на стор. 2.
        self.assertEqual(len(resp_p1.context["page_obj"]), 25)
        self.assertEqual(len(resp_p2.context["page_obj"]), 9)

    def test_csv_export_respects_filters_and_cyrillic(self):
        self.client.force_login(self.dg_admin)
        resp = self.client.get(
            reverse("governance:audit_list"),
            {"action": AuditEvent.Action.ACCESS_DENIED, "export": "csv"},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn("text/csv", resp["Content-Type"])

        raw = resp.content.decode("utf-8-sig")
        rows = list(csv.reader(io.StringIO(raw)))
        self.assertEqual(len(rows), 2)  # заголовок + 1 відфільтрований рядок
        self.assertEqual(rows[0][0], "Час")
        self.assertEqual(rows[1][1], "mechanic1")
        self.assertEqual(rows[1][3], AuditEvent.Action.ACCESS_DENIED)
        self.assertIn("Немає активної згоди власника", rows[1][7])


class RetentionTests(TestCase):
    def setUp(self):
        self.now = timezone.now()
        self.station = Organization.objects.create(
            name="Станція", kind=Organization.Kind.TEST_STATION, api_key="ret-key"
        )
        self.service = Organization.objects.create(name="СТО", kind=Organization.Kind.SERVICE)
        self.owner = _create_user("owner_ret", Role.OWNER)

        # 1. Авто зі старим тестом (> 3 років) — підлягає анонімізації.
        self.old_vin = "WVWZZZ1JZXW000099"
        self.old_vehicle = Vehicle.objects.create(
            vin=self.old_vin,
            owner=self.owner,
            make="Volkswagen",
            model="Passat",
            year=2011,
        )
        self.old_session = TestSession.objects.create(
            vehicle=self.old_vehicle,
            station=self.station,
            started_at=self.now - timedelta(days=365 * 3 + 5),
            status=TestSession.Status.ANALYZED,
        )
        self.old_cp = CriticalPoint.objects.create(
            session=self.old_session,
            component="Гальмівна система",
            parameter="brake_pad_mm",
            position="FL",
            value=2.0,
            threshold="< 3 mm",
            severity=CriticalPoint.Severity.CRITICAL,
            description="Знос",
        )

        # 2. Свіже авто з показниками віком 366 днів (видалити) та 364 дні (зберегти).
        self.fresh_vehicle = Vehicle.objects.create(
            vin="VF1RFB00X56123499",
            owner=self.owner,
            make="Renault",
            model="Megane",
            year=2020,
        )
        self.mid_session = TestSession.objects.create(
            vehicle=self.fresh_vehicle,
            station=self.station,
            started_at=self.now - timedelta(days=366),
            status=TestSession.Status.ANALYZED,
        )
        self.reading_expired = TelemetryReading.objects.create(
            session=self.mid_session,
            parameter="brake_pad_mm",
            position="FL",
            value=6.0,
            unit="mm",
            recorded_at=self.now - timedelta(days=366),
        )
        self.reading_kept = TelemetryReading.objects.create(
            session=self.mid_session,
            parameter="brake_pad_mm",
            position="FR",
            value=6.5,
            unit="mm",
            recorded_at=self.now - timedelta(days=364),
        )
        self.mid_cp = CriticalPoint.objects.create(
            session=self.mid_session,
            component="Шини",
            parameter="tire_tread_mm",
            position="FL",
            value=2.5,
            threshold="< 3 mm",
            severity=CriticalPoint.Severity.WARNING,
            description="Протектор",
        )

        # 3. Згоди: прострочена > 3 роки, відкликана > 3 роки, активна, нещодавно відкликана.
        self.consent_old_expired = Consent.objects.create(
            vehicle=self.fresh_vehicle,
            grantee=self.service,
            scope=Consent.Scope.FULL_HISTORY,
            purpose="Стара прострочена",
            expires_at=self.now - timedelta(days=365 * 3 + 10),
        )
        self.consent_old_revoked = Consent.objects.create(
            vehicle=self.fresh_vehicle,
            grantee=self.service,
            scope=Consent.Scope.REPORT_SUMMARY,
            purpose="Стара відкликана",
            expires_at=self.now + timedelta(days=10),
            revoked_at=self.now - timedelta(days=365 * 3 + 2),
        )
        self.consent_active = Consent.objects.create(
            vehicle=self.fresh_vehicle,
            grantee=self.service,
            scope=Consent.Scope.FULL_HISTORY,
            purpose="Активна",
            expires_at=self.now + timedelta(days=180),
        )
        self.consent_recent_revoked = Consent.objects.create(
            vehicle=self.fresh_vehicle,
            grantee=self.service,
            scope=Consent.Scope.REPORT_SUMMARY,
            purpose="Нещодавно відкликана",
            expires_at=self.now + timedelta(days=100),
            revoked_at=self.now - timedelta(days=30),
        )

        # 4. Події аудиту: стара (> 3 роки) та нова.
        self.old_audit = log_event(AuditEvent.Action.LOGIN, AuditEvent.Result.SUCCESS, actor=self.owner)
        AuditEvent.objects.filter(pk=self.old_audit.pk).update(
            timestamp=self.now - timedelta(days=365 * 3 + 1)
        )
        self.new_audit = log_event(AuditEvent.Action.LOGIN, AuditEvent.Result.SUCCESS, actor=self.owner)

    def test_dry_run_makes_no_changes(self):
        out = io.StringIO()
        call_command("apply_retention", "--dry-run", stdout=out)
        output = out.getvalue()
        self.assertIn("DRY-RUN", output)

        # У БД нічого не змінилося і подію retention_run не створено.
        self.assertEqual(TelemetryReading.objects.count(), 2)
        self.old_vehicle.refresh_from_db()
        self.assertFalse(self.old_vehicle.anonymized)
        self.assertEqual(self.old_vehicle.vin, self.old_vin)
        self.assertEqual(Consent.objects.count(), 4)
        self.assertEqual(AuditEvent.objects.count(), 2)
        self.assertFalse(AuditEvent.objects.filter(action=AuditEvent.Action.RETENTION_RUN).exists())

    def test_apply_retention_and_idempotency(self):
        out = io.StringIO()
        call_command("apply_retention", stdout=out)

        # 1. Телеметрія: 366 днів видалено, 364 дні збережено; TestSession і CriticalPoint лишились.
        self.assertFalse(TelemetryReading.objects.filter(pk=self.reading_expired.pk).exists())
        self.assertTrue(TelemetryReading.objects.filter(pk=self.reading_kept.pk).exists())
        self.assertTrue(TestSession.objects.filter(pk=self.mid_session.pk).exists())
        self.assertTrue(CriticalPoint.objects.filter(pk=self.mid_cp.pk).exists())

        # 2. Анонімізація старого авто (VIN -> SHA-256, owner=None, anonymized=True).
        self.old_vehicle.refresh_from_db()
        expected_hash = hashlib.sha256(self.old_vin.encode("utf-8")).hexdigest()
        self.assertEqual(len(self.old_vehicle.vin), 64)
        self.assertEqual(self.old_vehicle.vin, expected_hash)
        self.assertIsNone(self.old_vehicle.owner)
        self.assertTrue(self.old_vehicle.anonymized)
        self.assertTrue(CriticalPoint.objects.filter(pk=self.old_cp.pk).exists())

        # Свіже авто не зачеплене.
        self.fresh_vehicle.refresh_from_db()
        self.assertFalse(self.fresh_vehicle.anonymized)
        self.assertEqual(self.fresh_vehicle.owner, self.owner)

        # Авто зникло з /garage/ власника.
        self.client.force_login(self.owner)
        garage_html = self.client.get("/garage/").content.decode()
        self.assertNotIn(self.old_vin, garage_html)
        self.assertIn(self.fresh_vehicle.vin, garage_html)

        # 3. Згоди: старі видалено, активна та нещодавно відкликана збережені.
        self.assertFalse(Consent.objects.filter(pk=self.consent_old_expired.pk).exists())
        self.assertFalse(Consent.objects.filter(pk=self.consent_old_revoked.pk).exists())
        self.assertTrue(Consent.objects.filter(pk=self.consent_active.pk).exists())
        self.assertTrue(Consent.objects.filter(pk=self.consent_recent_revoked.pk).exists())

        # 4. Аудит: стару подію видалено, нову збережено, створено retention_run зі статистикою.
        self.assertFalse(AuditEvent.objects.filter(pk=self.old_audit.pk).exists())
        self.assertTrue(AuditEvent.objects.filter(pk=self.new_audit.pk).exists())

        retention_event = AuditEvent.objects.filter(action=AuditEvent.Action.RETENTION_RUN).first()
        self.assertIsNotNone(retention_event)
        self.assertEqual(retention_event.details["telemetry_readings_deleted"], 1)
        self.assertEqual(retention_event.details["vehicles_anonymized"], 1)
        self.assertEqual(retention_event.details["consents_deleted"], 2)
        self.assertEqual(retention_event.details["audit_events_deleted"], 1)

        # 5. Повторний запуск: нічого додатково не змінює (нульова статистика).
        second_stats = run_retention(dry_run=False)
        self.assertEqual(second_stats["telemetry_readings_deleted"], 0)
        self.assertEqual(second_stats["vehicles_anonymized"], 0)
        self.assertEqual(second_stats["consents_deleted"], 0)
        self.assertEqual(second_stats["audit_events_deleted"], 0)
