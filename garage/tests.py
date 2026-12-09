import json
from datetime import timedelta
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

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
from telemetry.catalog import PARAMETER_CATALOG

from .charts import THRESHOLD_LINES, build_report_data, session_verdict

User = get_user_model()
PASSWORD = "demo12345"
VIN_OWN = "WVWZZZ1JZXW000001"
VIN_OTHER = "JTDKB20U093123456"


def make_user(username, role, organization=None):
    user = User.objects.create_user(username=username, password=PASSWORD)
    Profile.objects.create(user=user, role=role, organization=organization)
    return user


class GarageFixture(TestCase):
    """Власна фікстура: два власники, станція, СТО, страхова, регулятор, тести з критичними точками."""

    @classmethod
    def setUpTestData(cls):
        cls.station = Organization.objects.create(
            name="ТехТест Львів", kind=Organization.Kind.TEST_STATION, api_key="k1"
        )
        cls.service = Organization.objects.create(name="СТО «АвтоМайстер»", kind=Organization.Kind.SERVICE)
        cls.insurer = Organization.objects.create(name="Страхова «Гарант»", kind=Organization.Kind.INSURER)
        cls.regulator = Organization.objects.create(name="Інспекція", kind=Organization.Kind.REGULATOR)

        cls.owner = make_user("owner1", Role.OWNER)
        cls.other_owner = make_user("owner2", Role.OWNER)
        cls.mechanic = make_user("mechanic1", Role.MECHANIC, cls.service)

        cls.car = Vehicle.objects.create(vin=VIN_OWN, owner=cls.owner, make="Volkswagen", model="Golf", year=2016)
        cls.other_car = Vehicle.objects.create(
            vin=VIN_OTHER, owner=cls.other_owner, make="Toyota", model="Prius", year=2012
        )

        now = timezone.now()
        cls.old_test = TestSession.objects.create(
            vehicle=cls.car, station=cls.station, started_at=now - timedelta(days=30), status="analyzed"
        )
        TelemetryReading.objects.create(
            session=cls.old_test, parameter="brake_pad_mm", position="FL", value=8.0, unit="mm", recorded_at=now
        )

        cls.broken_test = TestSession.objects.create(
            vehicle=cls.car, station=cls.station, started_at=now - timedelta(hours=1),
            status="analyzed", dtc_codes=["C0035"],
        )
        for position, value in (("FL", 2.1), ("FR", 3.6), ("RL", 8.0)):
            TelemetryReading.objects.create(
                session=cls.broken_test, parameter="brake_pad_mm", position=position,
                value=value, unit="mm", recorded_at=now,
            )
        TelemetryReading.objects.create(
            session=cls.broken_test, parameter="battery_voltage_v", value=12.6, unit="V", recorded_at=now
        )
        CriticalPoint.objects.create(
            session=cls.broken_test, component="Гальмівна система", parameter="brake_pad_mm", position="FL",
            value=2.1, threshold="< 3 mm", severity="critical", description="Критичне відхилення",
        )
        CriticalPoint.objects.create(
            session=cls.broken_test, component="Гальмівна система", parameter="brake_pad_mm", position="FR",
            value=3.6, threshold="< 4 mm", severity="warning", description="Попередження",
        )
        CriticalPoint.objects.create(
            session=cls.broken_test, component="Шасі / ABS", parameter="C0035", value=None,
            threshold="DTC C***", severity="critical", description="Код несправності",
        )

        cls.rejected_test = TestSession.objects.create(
            vehicle=cls.car, station=cls.station, started_at=now - timedelta(days=60), status="rejected",
            quality_errors=["Q4: значення 25.0 поза допустимим діапазоном"],
        )
        cls.other_test = TestSession.objects.create(
            vehicle=cls.other_car, station=cls.station, started_at=now, status="analyzed"
        )

    def login(self, user=None):
        self.client.force_login(user or self.owner)

    def audit(self, action):
        return AuditEvent.objects.filter(action=action)


class AccessTests(GarageFixture):
    def test_anonymous_is_sent_to_login(self):
        response = self.client.get(reverse("garage:vehicle_list"))
        self.assertRedirects(response, "/accounts/login/?next=/garage/", fetch_redirect_response=False)

    def test_other_roles_get_403_and_audit(self):
        self.login(self.mechanic)
        response = self.client.get(reverse("garage:vehicle_list"))
        self.assertEqual(response.status_code, 403)
        self.assertTrue(self.audit("access_denied").filter(actor=self.mechanic).exists())

    def test_owner_sees_only_own_vehicles(self):
        self.login()
        response = self.client.get(reverse("garage:vehicle_list"))
        self.assertContains(response, VIN_OWN)
        self.assertNotContains(response, VIN_OTHER)

    def test_last_test_is_the_newest_one(self):
        self.login()
        response = self.client.get(reverse("garage:vehicle_list"))
        self.assertContains(response, reverse("garage:report", args=[self.broken_test.pk]))
        self.assertContains(response, "Критично")

    def test_foreign_vehicle_history_is_403_and_audited(self):
        self.login()
        response = self.client.get(reverse("garage:vehicle_detail", args=[VIN_OTHER]))
        self.assertEqual(response.status_code, 403)
        event = self.audit("access_denied").get(actor=self.owner)
        self.assertEqual(event.result, "denied")
        self.assertEqual(event.details["reason"], "not_owner")
        self.assertNotIn(VIN_OTHER, json.dumps(event.details), "повний чужий VIN не пишемо в журнал")

    def test_unknown_vin_looks_the_same_as_foreign(self):
        self.login()
        response = self.client.get(reverse("garage:vehicle_detail", args=["AAAAAAAAAAAAAAAAA"]))
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.audit("access_denied").get().details["reason"], "not_found")

    def test_foreign_report_is_403_and_not_logged_as_view(self):
        self.login()
        response = self.client.get(reverse("garage:report", args=[self.other_test.pk]))
        self.assertEqual(response.status_code, 403)
        self.assertTrue(self.audit("access_denied").filter(object_type="test_session").exists())
        self.assertFalse(self.audit("report_view").exists())

    def test_foreign_consents_page_is_403(self):
        self.login()
        response = self.client.post(
            reverse("garage:consents", args=[VIN_OTHER]),
            {"action": "grant", "grantee": self.service.pk, "scope": "full_history",
             "purpose": "x", "expires_on": "2099-01-01"},
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Consent.objects.exists())


class HistoryAndReportTests(GarageFixture):
    def test_history_lists_tests_newest_first(self):
        self.login()
        response = self.client.get(reverse("garage:vehicle_detail", args=[VIN_OWN]))
        self.assertEqual(response.status_code, 200)
        ids = [t.pk for t in response.context["tests"]]
        self.assertEqual(ids, [self.broken_test.pk, self.old_test.pk, self.rejected_test.pk])
        self.assertContains(response, "Дані відхилено")

    def test_report_shows_verdict_critical_points_and_logs_view(self):
        self.login()
        response = self.client.get(reverse("garage:report", args=[self.broken_test.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["verdict"]["key"], "critical")
        self.assertEqual(response.context["critical_count"], 2)
        self.assertEqual(response.context["warning_count"], 1)
        self.assertContains(response, "Код несправності C0035")
        self.assertContains(response, 'class="badge badge-critical"')
        # критичні точки йдуть першими
        self.assertEqual(response.context["critical_points"][0].severity, "critical")

        event = self.audit("report_view").get()
        self.assertEqual(event.actor, self.owner)
        self.assertEqual(event.actor_role, "owner")
        self.assertEqual(event.object_id, str(self.broken_test.pk))
        self.assertEqual(event.result, "success")

    def test_report_passes_chart_data_through_json_script(self):
        self.login()
        response = self.client.get(reverse("garage:report", args=[self.broken_test.pk]))
        self.assertContains(response, '<script id="chart-data" type="application/json">')
        self.assertContains(response, "garage/report_chart.js")
        groups = response.context["groups"]
        pads = next(g for g in groups if g["parameter"] == "brake_pad_mm")
        self.assertEqual([p["status"] for p in pads["points"]], ["critical", "warning", "ok"])
        self.assertEqual(pads["thresholds"], {"warning": [4.0], "critical": [3.0]})

    def test_rejected_report_shows_quality_errors_without_chart(self):
        self.login()
        response = self.client.get(reverse("garage:report", args=[self.rejected_test.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Чому дані відхилено")
        self.assertContains(response, "Q4: значення 25.0")
        self.assertNotContains(response, "garage/report_chart.js")

    def test_healthy_report(self):
        self.login()
        response = self.client.get(reverse("garage:report", args=[self.old_test.pk]))
        self.assertEqual(response.context["verdict"]["key"], "ok")
        self.assertContains(response, "Справний")


class ConsentTests(GarageFixture):
    def url(self, vin=VIN_OWN):
        return reverse("garage:consents", args=[vin])

    def grant(self, **overrides):
        data = {
            "action": "grant",
            "grantee": self.service.pk,
            "scope": "full_history",
            "purpose": "Ремонт гальм",
            "expires_on": (timezone.localdate() + timedelta(days=90)).isoformat(),
        }
        data.update(overrides)
        return self.client.post(self.url(), data)

    def test_page_lists_only_service_and_insurer(self):
        self.login()
        response = self.client.get(self.url())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "СТО «АвтоМайстер»")
        self.assertContains(response, "Страхова «Гарант»")
        self.assertNotContains(response, "Інспекція")
        self.assertNotContains(response, "ТехТест Львів")

    def test_grant_creates_consent_and_logs_event(self):
        self.login()
        response = self.grant()
        self.assertRedirects(response, self.url())
        consent = Consent.objects.get()
        self.assertEqual((consent.vehicle, consent.grantee, consent.scope), (self.car, self.service, "full_history"))
        self.assertTrue(consent.is_active())
        self.assertEqual(timezone.localtime(consent.expires_at).date(), timezone.localdate() + timedelta(days=90))

        event = self.audit("consent_grant").get()
        self.assertEqual(event.object_id, str(consent.pk))
        self.assertEqual(event.details["scope"], "full_history")

    def test_grant_validation_errors(self):
        self.login()
        cases = [
            ({"expires_on": timezone.localdate().isoformat()}, "пізніше за сьогодні"),
            ({"purpose": ""}, "Вкажіть мету"),
            ({"grantee": self.regulator.pk}, "не можна надати згоду"),
            ({"scope": "everything"}, "Select a valid choice"),
        ]
        for overrides, message in cases:
            with self.subTest(overrides=overrides):
                response = self.grant(**overrides)
                self.assertEqual(response.status_code, 200)
                if message != "Select a valid choice":
                    self.assertContains(response, message)
                self.assertTrue(response.context["form"].errors)
        self.assertFalse(Consent.objects.exists())
        self.assertFalse(self.audit("consent_grant").exists())

    def test_duplicate_active_consent_is_rejected(self):
        self.login()
        self.grant()
        response = self.grant(purpose="Ще раз")
        self.assertContains(response, "уже має активну згоду")
        self.assertEqual(Consent.objects.count(), 1)

    def test_revoke_sets_revoked_at_and_logs_event(self):
        consent = Consent.objects.create(
            vehicle=self.car, grantee=self.service, scope="full_history", purpose="ТО",
            expires_at=timezone.now() + timedelta(days=30),
        )
        self.login()
        response = self.client.post(self.url(), {"action": "revoke", "consent_id": consent.pk})
        self.assertRedirects(response, self.url())
        consent.refresh_from_db()
        self.assertIsNotNone(consent.revoked_at)
        self.assertFalse(consent.is_active())
        self.assertEqual(self.audit("consent_revoke").get().object_id, str(consent.pk))

        page = self.client.get(self.url())
        self.assertContains(page, "Відкликано")
        self.assertEqual(page.context["active_consents"], [])

    def test_cannot_revoke_consent_of_another_vehicle(self):
        foreign = Consent.objects.create(
            vehicle=self.other_car, grantee=self.service, scope="full_history", purpose="ТО",
            expires_at=timezone.now() + timedelta(days=30),
        )
        self.login()
        response = self.client.post(self.url(), {"action": "revoke", "consent_id": foreign.pk})
        self.assertEqual(response.status_code, 404)
        foreign.refresh_from_db()
        self.assertIsNone(foreign.revoked_at)

    def test_revoking_twice_is_harmless(self):
        consent = Consent.objects.create(
            vehicle=self.car, grantee=self.insurer, scope="report_summary", purpose="КАСКО",
            expires_at=timezone.now() + timedelta(days=30), revoked_at=timezone.now(),
        )
        self.login()
        self.client.post(self.url(), {"action": "revoke", "consent_id": consent.pk})
        self.assertFalse(self.audit("consent_revoke").exists())

    def test_expired_consent_is_listed_as_inactive(self):
        Consent.objects.create(
            vehicle=self.car, grantee=self.insurer, scope="report_summary", purpose="КАСКО",
            expires_at=timezone.now() - timedelta(days=1),
        )
        self.login()
        response = self.client.get(self.url())
        self.assertContains(response, "Термін минув")


class ChartLogicTests(SimpleTestCase):
    def test_threshold_lines_match_telemetry_catalog(self):
        """Лінії на графіку стоять саме там, де каталог telemetry змінює рівень."""
        self.assertEqual(set(THRESHOLD_LINES), set(PARAMETER_CATALOG))
        eps = 0.01
        for name, lines in THRESHOLD_LINES.items():
            spec = PARAMETER_CATALOG[name]
            for level, check in (("warning", spec.is_warning), ("critical", spec.is_critical)):
                for value in lines[level]:
                    with self.subTest(parameter=name, level=level, value=value):
                        self.assertNotEqual(check(value - eps), check(value + eps))

    def test_verdict(self):
        self.assertEqual(session_verdict("rejected", {"critical"}), "rejected")
        self.assertEqual(session_verdict("analyzed", {"warning", "critical"}), "critical")
        self.assertEqual(session_verdict("analyzed", {"warning"}), "warning")
        self.assertEqual(session_verdict("analyzed", set()), "ok")

    def test_build_report_data_orders_and_marks_points(self):
        readings = [
            {"parameter": "tire_pressure_kpa", "position": "RR", "value": 230.0, "unit": "kPa"},
            {"parameter": "tire_pressure_kpa", "position": "FL", "value": 170.0, "unit": "kPa"},
            {"parameter": "brake_pad_mm", "position": "FL", "value": 8.0, "unit": "mm"},
            {"parameter": "unknown_param", "position": "", "value": 1.0, "unit": "x"},
        ]
        cps = [{"parameter": "tire_pressure_kpa", "position": "FL", "severity": "critical"}]
        groups = build_report_data(readings, cps)
        self.assertEqual([g["parameter"] for g in groups], ["brake_pad_mm", "tire_pressure_kpa"])
        tires = groups[1]
        self.assertEqual([p["position"] for p in tires["points"]], ["FL", "RR"])
        self.assertEqual([p["status"] for p in tires["points"]], ["critical", "ok"])
        self.assertEqual([p["x"] for p in tires["points"]], [1, 2])
        # вісь Y охоплює і значення, і всі пороги, але не виходить за допустимий діапазон
        self.assertLessEqual(tires["y_min"], 170.0)
        self.assertGreaterEqual(tires["y_max"], 320.0)
        self.assertGreaterEqual(tires["y_min"], 0.0)
        self.assertLessEqual(tires["y_max"], 600.0)


class QaAcceptanceCommandTests(TestCase):
    def test_all_runnable_cases_pass_and_database_is_unchanged(self):
        out = StringIO()
        call_command("qa_acceptance", stdout=out)
        report = out.getvalue()
        self.assertIn("не пройдено 0, помилок 0", report)
        self.assertNotIn("FAIL", report)
        # прогін відкочує все, навіть seed_demo
        self.assertFalse(TestSession.objects.exists())
        self.assertFalse(AuditEvent.objects.exists())
        self.assertFalse(get_user_model().objects.exists())

    def test_filter_by_use_case(self):
        out = StringIO()
        call_command("qa_acceptance", "--uc", "uc-05", "--markdown", stdout=out)
        rows = [line for line in out.getvalue().splitlines() if line.startswith("| TC-")]
        self.assertEqual(len(rows), 8)
        self.assertTrue(all(row.startswith("| TC-05-") and row.endswith("| Пройдено |") for row in rows))
