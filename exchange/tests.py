"""Тести модуля керованого обміну даними exchange/ (KAN-44, UC-04)."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.models import (
    AuditEvent,
    Consent,
    CriticalPoint,
    DataRequest,
    Organization,
    Profile,
    Role,
    TelemetryReading,
    TestSession,
    Vehicle,
)
from core.permissions import mask_vin
from exchange.policy import can_access

User = get_user_model()
PASSWORD = "test-password-123"


def _create_user(username, role, organization=None, first_name="", last_name=""):
    user = User.objects.create_user(
        username=username,
        password=PASSWORD,
        first_name=first_name,
        last_name=last_name,
    )
    Profile.objects.create(user=user, role=role, organization=organization)
    return user


class ExchangeBaseTestCase(TestCase):
    def setUp(self):
        self.now = timezone.now()
        self.station = Organization.objects.create(
            name="Тестова станція «ТехТест Львів»",
            kind=Organization.Kind.TEST_STATION,
            api_key="test-station-key",
        )
        self.service = Organization.objects.create(
            name="СТО «АвтоМайстер»",
            kind=Organization.Kind.SERVICE,
        )
        self.other_service = Organization.objects.create(
            name="СТО «Інший Сервіс»",
            kind=Organization.Kind.SERVICE,
        )
        self.insurer_org = Organization.objects.create(
            name="Страхова компанія «Гарант»",
            kind=Organization.Kind.INSURER,
        )
        self.regulator_org = Organization.objects.create(
            name="Державна інспекція техконтролю",
            kind=Organization.Kind.REGULATOR,
        )

        self.owner1 = _create_user("owner1", Role.OWNER, first_name="Олена", last_name="Коваль")
        self.owner2 = _create_user("owner2", Role.OWNER, first_name="Андрій", last_name="Мельник")
        self.operator = _create_user("operator1", Role.STATION_OPERATOR, self.station)
        self.mechanic = _create_user("mechanic1", Role.MECHANIC, self.service)
        self.other_mechanic = _create_user("mechanic2", Role.MECHANIC, self.other_service)
        self.insurer = _create_user("insurer1", Role.INSURER, self.insurer_org)
        self.inspector = _create_user("inspector1", Role.INSPECTOR, self.regulator_org)
        self.dg_admin = _create_user("dgadmin1", Role.DG_ADMIN)

        self.golf = Vehicle.objects.create(
            vin="WVWZZZ1JZXW000001",
            owner=self.owner1,
            make="Volkswagen",
            model="Golf",
            year=2016,
        )
        self.bmw = Vehicle.objects.create(
            vin="WBA3A5C51DF123456",
            owner=self.owner2,
            make="BMW",
            model="320i",
            year=2014,
        )

        self.session_old = TestSession.objects.create(
            vehicle=self.golf,
            station=self.station,
            operator=self.operator,
            started_at=self.now - timedelta(days=30),
            status=TestSession.Status.ANALYZED,
            dtc_codes=[],
        )
        TelemetryReading.objects.create(
            session=self.session_old,
            parameter="coolant_temp_c",
            position="",
            value=91.5,
            unit="°C",
            recorded_at=self.now - timedelta(days=30),
        )

        self.session_latest = TestSession.objects.create(
            vehicle=self.golf,
            station=self.station,
            operator=self.operator,
            started_at=self.now - timedelta(hours=2),
            status=TestSession.Status.ANALYZED,
            dtc_codes=["C0035"],
        )
        TelemetryReading.objects.create(
            session=self.session_latest,
            parameter="brake_pad_mm",
            position="FL",
            value=2.1,
            unit="mm",
            recorded_at=self.now - timedelta(hours=2),
        )
        TelemetryReading.objects.create(
            session=self.session_latest,
            parameter="battery_voltage_v",
            position="",
            value=12.6,
            unit="V",
            recorded_at=self.now - timedelta(hours=2),
        )
        CriticalPoint.objects.create(
            session=self.session_latest,
            component="Гальмівна система",
            parameter="brake_pad_mm",
            position="FL",
            value=2.1,
            threshold="< 3 mm",
            severity=CriticalPoint.Severity.CRITICAL,
            description="Критичний знос гальмівних колодок (FL)",
        )
        CriticalPoint.objects.create(
            session=self.session_latest,
            component="Шасі / ABS",
            parameter="C0035",
            position="",
            value=None,
            threshold="DTC C*",
            severity=CriticalPoint.Severity.CRITICAL,
            description="Код несправності C0035",
        )


class PolicyTests(ExchangeBaseTestCase):
    def test_unknown_vehicle_denied(self):
        allowed, reason = can_access(self.mechanic, None, Consent.Scope.FULL_HISTORY)
        self.assertFalse(allowed)
        self.assertIn("не знайдено", reason)

    def test_anonymized_vehicle_denied(self):
        self.golf.anonymized = True
        self.golf.owner = None
        self.golf.save()
        allowed, reason = can_access(self.mechanic, self.golf, Consent.Scope.FULL_HISTORY)
        self.assertFalse(allowed)
        self.assertIn("анонімізовано", reason)

    def test_owner_access_own_and_foreign(self):
        self.assertTrue(can_access(self.owner1, self.golf, Consent.Scope.FULL_HISTORY)[0])
        self.assertFalse(can_access(self.owner1, self.bmw, Consent.Scope.FULL_HISTORY)[0])

    def test_station_operator_access(self):
        self.assertTrue(can_access(self.operator, self.golf, Consent.Scope.FULL_HISTORY)[0])
        self.assertFalse(can_access(self.operator, self.bmw, Consent.Scope.FULL_HISTORY)[0])

    def test_mechanic_with_active_full_history_consent(self):
        Consent.objects.create(
            vehicle=self.golf,
            grantee=self.service,
            scope=Consent.Scope.FULL_HISTORY,
            purpose="ТО",
            expires_at=self.now + timedelta(days=30),
        )
        self.assertTrue(can_access(self.mechanic, self.golf, Consent.Scope.FULL_HISTORY)[0])
        self.assertTrue(can_access(self.mechanic, self.golf, Consent.Scope.REPORT_SUMMARY)[0])
        # Інша СТО не має згоди.
        self.assertFalse(can_access(self.other_mechanic, self.golf, Consent.Scope.FULL_HISTORY)[0])

    def test_mechanic_without_consent_denied(self):
        allowed, reason = can_access(self.mechanic, self.golf, Consent.Scope.FULL_HISTORY)
        self.assertFalse(allowed)
        self.assertIn("Немає активної згоди власника", reason)

    def test_mechanic_with_only_summary_consent_denied_full_history(self):
        Consent.objects.create(
            vehicle=self.golf,
            grantee=self.service,
            scope=Consent.Scope.REPORT_SUMMARY,
            purpose="Оцінка",
            expires_at=self.now + timedelta(days=30),
        )
        allowed, _ = can_access(self.mechanic, self.golf, Consent.Scope.FULL_HISTORY)
        self.assertFalse(allowed)

    def test_mechanic_with_revoked_consent_denied(self):
        Consent.objects.create(
            vehicle=self.golf,
            grantee=self.service,
            scope=Consent.Scope.FULL_HISTORY,
            purpose="ТО",
            expires_at=self.now + timedelta(days=30),
            revoked_at=self.now - timedelta(minutes=5),
        )
        allowed, reason = can_access(self.mechanic, self.golf, Consent.Scope.FULL_HISTORY)
        self.assertFalse(allowed)
        self.assertIn("відкликано", reason)

    def test_mechanic_with_expired_consent_denied(self):
        Consent.objects.create(
            vehicle=self.golf,
            grantee=self.service,
            scope=Consent.Scope.FULL_HISTORY,
            purpose="ТО",
            expires_at=self.now - timedelta(days=1),
        )
        allowed, reason = can_access(self.mechanic, self.golf, Consent.Scope.FULL_HISTORY)
        self.assertFalse(allowed)
        self.assertIn("термін дії згоди минув", reason)

    def test_insurer_report_summary_with_summary_or_full_consent(self):
        # Без згоди -> відмова.
        self.assertFalse(can_access(self.insurer, self.golf, Consent.Scope.REPORT_SUMMARY)[0])

        # Згода report_summary -> дозволено report_summary, заборонено full_history.
        consent = Consent.objects.create(
            vehicle=self.golf,
            grantee=self.insurer_org,
            scope=Consent.Scope.REPORT_SUMMARY,
            purpose="КАСКО",
            expires_at=self.now + timedelta(days=30),
        )
        self.assertTrue(can_access(self.insurer, self.golf, Consent.Scope.REPORT_SUMMARY)[0])
        allowed_full, reason_full = can_access(self.insurer, self.golf, Consent.Scope.FULL_HISTORY)
        self.assertFalse(allowed_full)
        self.assertIn("недоступний для ролі", reason_full)

        # Навіть зі згодою full_history страховик може запитувати лише report_summary.
        consent.scope = Consent.Scope.FULL_HISTORY
        consent.save()
        self.assertTrue(can_access(self.insurer, self.golf, Consent.Scope.REPORT_SUMMARY)[0])
        self.assertFalse(can_access(self.insurer, self.golf, Consent.Scope.FULL_HISTORY)[0])

    def test_inspector_allowed_without_consent(self):
        allowed_sum, reason = can_access(self.inspector, self.golf, Consent.Scope.REPORT_SUMMARY)
        allowed_full, _ = can_access(self.inspector, self.golf, Consent.Scope.FULL_HISTORY)
        self.assertTrue(allowed_sum)
        self.assertTrue(allowed_full)
        self.assertIn("технічний контроль", reason)

    def test_dg_admin_denied_vehicle_data(self):
        self.assertFalse(can_access(self.dg_admin, self.golf, Consent.Scope.REPORT_SUMMARY)[0])


class ExchangeViewsTests(ExchangeBaseTestCase):
    def test_non_consumers_get_403_and_audit(self):
        for user in (self.owner1, self.operator, self.dg_admin):
            self.client.force_login(user)
            response = self.client.get(reverse("exchange:request_create"))
            self.assertEqual(response.status_code, 403)
            event = AuditEvent.objects.order_by("-pk").first()
            self.assertEqual(event.action, AuditEvent.Action.ACCESS_DENIED)
            self.assertEqual(event.actor, user)

    def test_mechanic_request_approved_and_view_full_history(self):
        Consent.objects.create(
            vehicle=self.golf,
            grantee=self.service,
            scope=Consent.Scope.FULL_HISTORY,
            purpose="Ремонт гальм",
            expires_at=self.now + timedelta(days=90),
        )
        self.client.force_login(self.mechanic)

        resp = self.client.post(
            reverse("exchange:request_create"),
            {
                "vin": self.golf.vin,
                "scope": Consent.Scope.FULL_HISTORY,
                "purpose": "Ремонт гальм",
            },
        )
        self.assertRedirects(resp, reverse("exchange:request_list"))

        req = DataRequest.objects.get()
        self.assertEqual(req.status, DataRequest.Status.APPROVED)
        self.assertEqual(req.vehicle, self.golf)

        req_event = AuditEvent.objects.filter(action=AuditEvent.Action.DATA_REQUEST).first()
        self.assertIsNotNone(req_event)
        self.assertEqual(req_event.result, AuditEvent.Result.SUCCESS)
        # Повний VIN не потрапляє в журнал аудиту.
        self.assertNotIn(self.golf.vin, str(req_event.details))

        view_resp = self.client.get(reverse("exchange:request_view", args=[req.pk]))
        self.assertEqual(view_resp.status_code, 200)
        html = view_resp.content.decode()
        self.assertIn(self.golf.vin, html)
        self.assertIn("brake_pad_mm", html)
        self.assertIn("coolant_temp_c", html)  # з попереднього тесту (повна історія)
        self.assertIn("C0035", html)
        # Персональних даних власника немає.
        self.assertNotIn("Олена", html)
        self.assertNotIn("Коваль", html)

        view_event = AuditEvent.objects.filter(action=AuditEvent.Action.REPORT_VIEW).first()
        self.assertIsNotNone(view_event)
        self.assertEqual(view_event.actor, self.mechanic)

    def test_revoked_consent_blocks_reopening_previously_approved_request(self):
        consent = Consent.objects.create(
            vehicle=self.golf,
            grantee=self.service,
            scope=Consent.Scope.FULL_HISTORY,
            purpose="Ремонт гальм",
            expires_at=self.now + timedelta(days=90),
        )
        self.client.force_login(self.mechanic)
        self.client.post(
            reverse("exchange:request_create"),
            {
                "vin": self.golf.vin,
                "scope": Consent.Scope.FULL_HISTORY,
                "purpose": "Ремонт гальм",
            },
        )
        req = DataRequest.objects.get()
        self.assertEqual(self.client.get(reverse("exchange:request_view", args=[req.pk])).status_code, 200)

        # Власник відкликає згоду.
        consent.revoked_at = timezone.now()
        consent.save(update_fields=["revoked_at"])

        # Повторне відкриття одразу забороняється.
        resp = self.client.get(reverse("exchange:request_view", args=[req.pk]))
        self.assertEqual(resp.status_code, 403)
        html = resp.content.decode()
        self.assertIn("Власник відкликав згоду", html)
        self.assertNotIn("brake_pad_mm", html)
        self.assertNotIn("C0035", html)

        last_event = AuditEvent.objects.order_by("-pk").first()
        self.assertEqual(last_event.action, AuditEvent.Action.ACCESS_DENIED)
        self.assertEqual(last_event.result, AuditEvent.Result.DENIED)

    def test_insurer_full_history_denied_and_report_summary_without_telemetry(self):
        Consent.objects.create(
            vehicle=self.golf,
            grantee=self.insurer_org,
            scope=Consent.Scope.REPORT_SUMMARY,
            purpose="КАСКО",
            expires_at=self.now + timedelta(days=90),
        )
        self.client.force_login(self.insurer)

        # Крок 3 демо: страховик просить full_history -> відмова.
        self.client.post(
            reverse("exchange:request_create"),
            {
                "vin": self.golf.vin,
                "scope": Consent.Scope.FULL_HISTORY,
                "purpose": "Повна перевірка",
            },
        )
        denied_req = DataRequest.objects.order_by("-pk").first()
        self.assertEqual(denied_req.status, DataRequest.Status.DENIED)
        self.assertIn("недоступний для ролі", denied_req.denial_reason)
        self.assertEqual(
            AuditEvent.objects.order_by("-pk").first().action,
            AuditEvent.Action.ACCESS_DENIED,
        )

        # Запит report_summary -> дозволено, але без сирої телеметрії (battery_voltage_v, coolant_temp_c).
        self.client.post(
            reverse("exchange:request_create"),
            {
                "vin": self.golf.vin,
                "scope": Consent.Scope.REPORT_SUMMARY,
                "purpose": "Оформлення КАСКО",
            },
        )
        ok_req = DataRequest.objects.order_by("-pk").first()
        self.assertEqual(ok_req.status, DataRequest.Status.APPROVED)

        view_resp = self.client.get(reverse("exchange:request_view", args=[ok_req.pk]))
        self.assertEqual(view_resp.status_code, 200)
        html = view_resp.content.decode()
        self.assertIn("Гальмівна система", html)
        self.assertIn("C0035", html)
        self.assertNotIn("battery_voltage_v", html)
        self.assertNotIn("12.6", html)
        self.assertNotIn("coolant_temp_c", html)
        self.assertNotIn("Олена", html)

    def test_inspector_sees_only_critical_points_and_masked_vin(self):
        self.client.force_login(self.inspector)
        resp = self.client.post(
            reverse("exchange:request_create"),
            {
                "vin": self.golf.vin,
                "scope": Consent.Scope.REPORT_SUMMARY,
                "purpose": "Плановий техконтроль",
            },
            follow=True,
        )
        self.assertEqual(resp.status_code, 200)
        masked = mask_vin(self.golf.vin)
        # Навіть на сторінці списку запитів і в flash-повідомленні інспектор не бачить повний VIN.
        list_html = resp.content.decode()
        self.assertIn(masked, list_html)
        self.assertNotIn(self.golf.vin, list_html)

        req = DataRequest.objects.get()
        self.assertEqual(req.status, DataRequest.Status.APPROVED)

        view_resp = self.client.get(reverse("exchange:request_view", args=[req.pk]))
        self.assertEqual(view_resp.status_code, 200)
        html = view_resp.content.decode()
        self.assertIn(masked, html)
        self.assertIn("Гальмівна система", html)
        self.assertIn("C0035", html)
        # Повний VIN, ім'я власника, марка/модель і сира телеметрія повністю відсутні.
        self.assertNotIn(self.golf.vin, html)
        self.assertNotIn("Олена", html)
        self.assertNotIn("Коваль", html)
        self.assertNotIn("Volkswagen", html)
        self.assertNotIn("Golf", html)
        self.assertNotIn("battery_voltage_v", html)
        self.assertNotIn("12.6", html)

    def test_unknown_vin_creates_denied_request_and_audit(self):
        self.client.force_login(self.mechanic)
        self.client.post(
            reverse("exchange:request_create"),
            {
                "vin": "AAAAAAAAAAAAAAAAA",
                "scope": Consent.Scope.FULL_HISTORY,
                "purpose": "Перевірка",
            },
        )
        req = DataRequest.objects.get()
        self.assertEqual(req.status, DataRequest.Status.DENIED)
        self.assertIsNone(req.vehicle)
        self.assertIn("не знайдено", req.denial_reason)
        event = AuditEvent.objects.order_by("-pk").first()
        self.assertEqual(event.action, AuditEvent.Action.ACCESS_DENIED)

    def test_cannot_open_another_users_request(self):
        Consent.objects.create(
            vehicle=self.golf,
            grantee=self.insurer_org,
            scope=Consent.Scope.REPORT_SUMMARY,
            purpose="КАСКО",
            expires_at=self.now + timedelta(days=30),
        )
        self.client.force_login(self.insurer)
        self.client.post(
            reverse("exchange:request_create"),
            {
                "vin": self.golf.vin,
                "scope": Consent.Scope.REPORT_SUMMARY,
                "purpose": "КАСКО",
            },
        )
        insurer_req = DataRequest.objects.get()

        self.client.force_login(self.mechanic)
        resp = self.client.get(reverse("exchange:request_view", args=[insurer_req.pk]))
        self.assertEqual(resp.status_code, 403)
        event = AuditEvent.objects.order_by("-pk").first()
        self.assertEqual(event.action, AuditEvent.Action.ACCESS_DENIED)
        self.assertEqual(event.actor, self.mechanic)
