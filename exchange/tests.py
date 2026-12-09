"""UC-04: матриця доступу (TC-04-01…TC-04-12 з docs/ostap/01_test_cases.md)."""
import json
from datetime import timedelta

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from core.models import AuditEvent, Consent, DataRequest, Organization, Vehicle
from telemetry.simulator import build_simulated_payload

from .policy import can_access, check_access

GOLF = "WVWZZZ1JZXW000001"
PRIUS = "JTDKB20U093123456"
BMW = "WBA3A5C51DF123456"
PASSWORD = "demo12345"


class ExchangeTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0)

    def setUp(self):
        self.upload(GOLF, "broken")

    def upload(self, vin, profile):
        payload = build_simulated_payload(vin=vin, profile=profile)
        response = self.client.post("/api/v1/telemetry/", data=json.dumps(payload), content_type="application/json",
                                    HTTP_X_STATION_KEY="station-demo-key-1")
        self.assertIn(response.status_code, (201, 422))
        return response

    def login(self, username):
        self.client.logout()
        self.assertTrue(self.client.login(username=username, password=PASSWORD))

    def ask(self, vin, scope, purpose="Перевірка перед ремонтом"):
        response = self.client.post("/exchange/request/", {"vin": vin, "scope": scope, "purpose": purpose})
        return response, DataRequest.objects.order_by("-pk").first()

    def last_event(self):
        return AuditEvent.objects.order_by("-pk").first()


class PolicyTests(ExchangeTestCase):
    def user(self, username):
        from django.contrib.auth import get_user_model
        return get_user_model().objects.get(username=username)

    def test_passport_signature_returns_pair(self):
        allowed, reason = can_access(self.user("mechanic1"), Vehicle.objects.get(vin=GOLF), Consent.Scope.FULL_HISTORY)
        self.assertTrue(allowed)
        self.assertIn("згод", reason)

    def test_matrix(self):
        golf, prius, bmw = (Vehicle.objects.get(vin=v) for v in (GOLF, PRIUS, BMW))
        FULL, SUMMARY = Consent.Scope.FULL_HISTORY, Consent.Scope.REPORT_SUMMARY
        cases = [
            ("mechanic1", golf, FULL, True, "consent"),
            ("mechanic1", golf, SUMMARY, True, "consent"),  # повна згода покриває підсумок
            ("mechanic1", prius, FULL, False, "no_consent"),  # згоду відкликано
            ("mechanic1", bmw, FULL, False, "no_consent"),
            ("insurer1", golf, SUMMARY, True, "consent"),
            ("insurer1", golf, FULL, False, "scope_not_allowed"),
            ("insurer1", bmw, SUMMARY, False, "no_consent"),
            ("inspector1", bmw, FULL, True, "legal_basis"),
            ("mechanic1", None, FULL, False, "vehicle_not_found"),
            ("owner1", golf, SUMMARY, False, "role_not_consumer"),
            ("dgadmin1", golf, SUMMARY, False, "role_not_consumer"),
        ]
        for username, vehicle, scope, allowed, code in cases:
            with self.subTest(user=username, vin=getattr(vehicle, "vin", None), scope=scope):
                decision = check_access(self.user(username), vehicle, scope)
                self.assertEqual((decision.allowed, decision.code), (allowed, code))

    def test_anonymized_vehicle_is_never_shared(self):
        golf = Vehicle.objects.get(vin=GOLF)
        golf.anonymized = True
        golf.save()
        self.assertEqual(check_access(self.user("inspector1"), golf, Consent.Scope.REPORT_SUMMARY).code, "vehicle_anonymized")


class RequestFlowTests(ExchangeTestCase):
    def test_tc_04_01_mechanic_with_consent_sees_full_history(self):
        self.login("mechanic1")
        response, req = self.ask(GOLF, "full_history")
        self.assertEqual(req.status, DataRequest.Status.APPROVED)
        self.assertRedirects(response, f"/exchange/view/{req.pk}/", fetch_redirect_response=False)
        self.assertEqual(self.last_event().action, AuditEvent.Action.DATA_REQUEST)
        page = self.client.get(f"/exchange/view/{req.pk}/")
        self.assertContains(page, "Показники датчиків")
        self.assertContains(page, "Критично")
        self.assertEqual(self.last_event().action, AuditEvent.Action.REPORT_VIEW)

    def test_tc_04_02_revoked_consent_denied(self):
        self.login("mechanic1")
        _, req = self.ask(PRIUS, "full_history")
        self.assertEqual(req.status, DataRequest.Status.DENIED)
        self.assertIn("Немає активної згоди", req.denial_reason)
        event = self.last_event()
        self.assertEqual((event.action, event.details["reason"]), (AuditEvent.Action.ACCESS_DENIED, "no_consent"))

    def test_tc_04_04_insurer_summary_has_no_sensor_values(self):
        self.login("insurer1")
        _, req = self.ask(GOLF, "report_summary", "Оформлення КАСКО")
        self.assertEqual(req.status, DataRequest.Status.APPROVED)
        page = self.client.get(f"/exchange/view/{req.pk}/")
        self.assertContains(page, "підсумок звіту")
        self.assertNotContains(page, "Показники датчиків")

    def test_tc_04_05_insurer_full_history_denied_for_role(self):
        self.login("insurer1")
        response, req = self.ask(GOLF, "full_history")
        self.assertEqual(req.status, DataRequest.Status.DENIED)
        self.assertIn("недоступний для ролі", req.denial_reason)
        self.assertRedirects(response, "/exchange/requests/", fetch_redirect_response=False)

    def test_tc_04_06_07_inspector_sees_only_critical_points_and_masked_vin(self):
        self.login("inspector1")
        _, req = self.ask(GOLF, "full_history", "Технічний контроль")
        self.assertEqual(req.status, DataRequest.Status.APPROVED)
        self.assertEqual(req.vin_requested, "WVW***********001")
        page = self.client.get(f"/exchange/view/{req.pk}/")
        html = page.content.decode()
        self.assertIn("WVW***********001", html)
        self.assertNotIn(GOLF, html)
        self.assertNotIn("Показники датчиків", html)
        self.assertNotIn("Коваль", html)  # прізвище власника
        self.assertNotIn("Попередження</span>", html)
        self.assertNotIn(GOLF, self.client.get("/exchange/requests/").content.decode())

    def test_tc_04_08_unknown_vin(self):
        self.login("mechanic1")
        _, req = self.ask("AAAAAAAAAAAAAAAAA", "full_history")
        self.assertEqual(req.status, DataRequest.Status.DENIED)
        self.assertIn("не знайдено", req.denial_reason)

    def test_invalid_vin_format_is_a_form_error(self):
        self.login("mechanic1")
        response, _ = self.ask("BAD-VIN", "full_history")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "17 символів")
        self.assertFalse(DataRequest.objects.exists())

    def test_tc_04_09_revocation_after_approval_blocks_reopening(self):
        self.login("mechanic1")
        _, req = self.ask(GOLF, "full_history")
        Consent.objects.filter(vehicle__vin=GOLF, grantee__kind=Organization.Kind.SERVICE).update(revoked_at=timezone.now())
        page = self.client.get(f"/exchange/view/{req.pk}/")
        self.assertContains(page, "Доступ припинено")
        self.assertNotContains(page, "Показники датчиків")
        event = self.last_event()
        self.assertEqual((event.action, event.details["stage"]), (AuditEvent.Action.ACCESS_DENIED, "reopen"))
        _, new_req = self.ask(GOLF, "full_history")
        self.assertEqual(new_req.status, DataRequest.Status.DENIED)

    def test_tc_04_10_expired_consent_denied(self):
        Consent.objects.filter(vehicle__vin=GOLF, grantee__kind=Organization.Kind.SERVICE).update(
            expires_at=timezone.now() - timedelta(days=1))
        self.login("mechanic1")
        _, req = self.ask(GOLF, "full_history")
        self.assertEqual(req.status, DataRequest.Status.DENIED)

    def test_tc_04_11_foreign_request_forbidden(self):
        self.login("insurer1")
        _, req = self.ask(GOLF, "report_summary")
        self.login("mechanic1")
        response = self.client.get(f"/exchange/view/{req.pk}/")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.last_event().details["reason"], "not_requester")

    def test_tc_04_12_non_consumer_forbidden(self):
        self.login("owner1")
        self.assertEqual(self.client.get("/exchange/request/").status_code, 403)
        self.assertEqual(self.last_event().action, AuditEvent.Action.ACCESS_DENIED)

    def test_audit_never_holds_full_vin(self):
        self.login("mechanic1")
        _, req = self.ask(GOLF, "full_history")
        self.client.get(f"/exchange/view/{req.pk}/")
        for event in AuditEvent.objects.all():
            self.assertNotIn(GOLF, json.dumps(event.details, ensure_ascii=False))

    def test_requests_list_shows_own_requests_only(self):
        self.login("insurer1")
        self.ask(GOLF, "full_history", "Мета страховика")
        self.login("mechanic1")
        self.ask(GOLF, "full_history", "Мета механіка")
        page = self.client.get("/exchange/requests/")
        self.assertContains(page, "Мета механіка")
        self.assertNotContains(page, "Мета страховика")


class EndToEndDemoTest(ExchangeTestCase):
    """E2E-01: обов'язковий демо-сценарій із 7 кроків (п. 5.1 методичних вказівок)."""

    def setUp(self):
        pass  # тест сам надсилає дані станції на кроці 2

    def test_e2e_01_seven_steps(self):
        # 1. Автентифікація і роль
        self.login("operator1")
        self.assertRedirects(self.client.get("/"), "/station/", fetch_redirect_response=False)
        # 2. Ініціювання обміну: станція передає тест, механік запитує повну історію
        self.assertEqual(self.upload(GOLF, "broken").status_code, 201)
        self.login("mechanic1")
        _, mech_req = self.ask(GOLF, "full_history")
        self.assertEqual(mech_req.status, DataRequest.Status.APPROVED)
        self.assertContains(self.client.get(f"/exchange/view/{mech_req.pk}/"), "Показники датчиків")
        # 3. Перевірка прав: страховик просить повну історію
        self.login("insurer1")
        _, ins_req = self.ask(GOLF, "full_history")
        self.assertIn("недоступний для ролі", ins_req.denial_reason)
        # 4. Перевірка згоди: власник відкликає згоду СТО
        self.login("owner1")
        consent = Consent.objects.get(vehicle__vin=GOLF, grantee__kind=Organization.Kind.SERVICE)
        self.client.post(f"/garage/{GOLF}/consents/", {"action": "revoke", "consent_id": consent.pk})
        consent.refresh_from_db()
        self.assertIsNotNone(consent.revoked_at)
        self.login("mechanic1")
        self.assertContains(self.client.get(f"/exchange/view/{mech_req.pk}/"), "Доступ припинено")
        _, again = self.ask(GOLF, "full_history")
        self.assertEqual(again.status, DataRequest.Status.DENIED)
        # 5. Перевірка якості: неякісний пакет відхилено
        self.assertEqual(self.upload(GOLF, "invalid").status_code, 422)
        # 6. Передача даних: інспектор бачить критичні точки з маскованим VIN, власник — свій звіт
        self.login("inspector1")
        _, insp_req = self.ask(GOLF, "report_summary", "Технічний контроль")
        page = self.client.get(f"/exchange/view/{insp_req.pk}/").content.decode()
        self.assertIn("WVW***********001", page)
        self.assertNotIn(GOLF, page)
        self.login("owner1")
        self.assertEqual(self.client.get(f"/garage/{GOLF}/").status_code, 200)
        # 7. Журнал аудиту містить події всіх кроків
        self.login("dgadmin1")
        page = self.client.get("/governance/audit/", {"page": 1})
        actions = set(AuditEvent.objects.values_list("action", flat=True))
        self.assertTrue({"login", "telemetry_upload", "quality_reject", "data_request", "access_denied",
                         "consent_revoke", "report_view"} <= actions)
        self.assertEqual(page.status_code, 200)
