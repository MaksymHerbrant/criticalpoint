"""UC-06 журнал аудиту (TC-06-01…05) і UC-07 політика зберігання (TC-07-01…06)."""
import io
import json
from datetime import timedelta

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from core.audit import log_event
from core.models import (AuditEvent, Consent, CriticalPoint, Organization, TelemetryReading, TestSession,
                         Vehicle)
from telemetry.simulator import build_simulated_payload

from .retention import anonymized_vin

GOLF = "WVWZZZ1JZXW000001"
PASSWORD = "demo12345"


class GovernanceTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0)

    def login(self, username):
        self.client.logout()
        self.assertTrue(self.client.login(username=username, password=PASSWORD))

    def upload(self, vin=GOLF, profile="broken"):
        payload = build_simulated_payload(vin=vin, profile=profile)
        return self.client.post("/api/v1/telemetry/", data=json.dumps(payload), content_type="application/json",
                                HTTP_X_STATION_KEY="station-demo-key-1")


class AuditLogTests(GovernanceTestCase):
    def test_tc_06_01_log_shows_events_newest_first(self):
        self.upload()
        self.login("dgadmin1")
        page = self.client.get("/governance/audit/")
        self.assertEqual(page.status_code, 200)
        events = list(page.context["page"].object_list)
        self.assertEqual(events[0].action, AuditEvent.Action.LOGIN)  # вхід dgadmin1 — найновіший
        actions = {e.action for e in events}
        self.assertIn(AuditEvent.Action.TELEMETRY_UPLOAD, actions)

    def test_tc_06_02_filters_combine(self):
        self.login("mechanic1")
        self.client.get("/governance/audit/")  # access_denied від mechanic1
        self.login("dgadmin1")
        page = self.client.get("/governance/audit/", {"action": "access_denied", "result": "denied", "user": "mechanic1",
                                                      "from": timezone.localdate().isoformat(),
                                                      "to": timezone.localdate().isoformat()})
        events = list(page.context["page"].object_list)
        self.assertEqual(len(events), 1)
        self.assertEqual((events[0].action, events[0].actor_label), ("access_denied", "mechanic1"))
        empty = self.client.get("/governance/audit/", {"action": "access_denied", "user": "insurer1"})
        self.assertEqual(empty.context["total"], 0)

    def test_tc_06_03_csv_export_matches_filter_and_reads_cyrillic(self):
        self.login("mechanic1")
        self.client.get("/governance/audit/")
        self.login("dgadmin1")
        response = self.client.get("/governance/audit/", {"action": "access_denied", "format": "csv"})
        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8")
        text = response.content.decode("utf-8")
        self.assertTrue(text.startswith("﻿"))
        rows = text.strip().splitlines()
        self.assertEqual(len(rows), 2)  # заголовок + одна подія
        self.assertIn("Доступ заборонено", rows[1])

    def test_tc_06_04_no_sensitive_data_in_log_or_csv(self):
        self.upload()
        log_event(AuditEvent.Action.DATA_REQUEST, AuditEvent.Result.SUCCESS, actor_label="legacy",
                  details={"vin": GOLF})  # старий запис із повним VIN
        self.client.post("/accounts/login/", {"username": "owner1", "password": "secret-wrong"})
        self.login("dgadmin1")
        html = self.client.get("/governance/audit/").content.decode()
        csv_text = self.client.get("/governance/audit/", {"format": "csv"}).content.decode()
        for text in (html, csv_text):
            self.assertNotIn(GOLF, text)
            self.assertNotIn("secret-wrong", text)
            self.assertIn("WVW***********001", text)

    def test_tc_06_05_other_roles_forbidden(self):
        self.login("mechanic1")
        self.assertEqual(self.client.get("/governance/audit/").status_code, 403)
        self.assertEqual(AuditEvent.objects.order_by("-pk").first().action, AuditEvent.Action.ACCESS_DENIED)


class RetentionTests(GovernanceTestCase):
    def setUp(self):
        self.upload()
        self.session = TestSession.objects.filter(vehicle__vin=GOLF, status="analyzed").latest("pk")
        now = timezone.now()
        readings = list(self.session.readings.order_by("pk"))
        self.old_reading, self.fresh_reading = readings[0], readings[1]
        TelemetryReading.objects.filter(pk=self.old_reading.pk).update(recorded_at=now - timedelta(days=366))
        TelemetryReading.objects.filter(pk=self.fresh_reading.pk).update(recorded_at=now - timedelta(days=364))

    def run_cmd(self, *args):
        out = io.StringIO()
        call_command("apply_retention", *args, stdout=out)
        return out.getvalue()

    def make_old_report(self):
        TestSession.objects.filter(vehicle__vin=GOLF).update(started_at=timezone.now() - timedelta(days=3 * 365 + 1))

    def test_tc_07_01_dry_run_changes_nothing(self):
        self.make_old_report()
        before = (TelemetryReading.objects.count(), Vehicle.objects.filter(anonymized=True).count(), AuditEvent.objects.count())
        out = self.run_cmd("--dry-run")
        self.assertIn("Пробний запуск", out)
        after = (TelemetryReading.objects.count(), Vehicle.objects.filter(anonymized=True).count(), AuditEvent.objects.count())
        self.assertEqual(before, after)

    def test_tc_07_02_old_telemetry_deleted_fresh_kept(self):
        cp_count = CriticalPoint.objects.filter(session=self.session).count()
        self.run_cmd()
        self.assertFalse(TelemetryReading.objects.filter(pk=self.old_reading.pk).exists())
        self.assertTrue(TelemetryReading.objects.filter(pk=self.fresh_reading.pk).exists())
        self.assertEqual(CriticalPoint.objects.filter(session=self.session).count(), cp_count)

    def test_tc_07_03_old_reports_anonymized(self):
        self.make_old_report()
        self.run_cmd()
        vehicle = Vehicle.objects.get(pk=self.session.vehicle_id)
        self.assertEqual(vehicle.vin, anonymized_vin(GOLF))
        self.assertEqual(len(vehicle.vin), 64)
        self.assertIsNone(vehicle.owner)
        self.assertTrue(vehicle.anonymized)
        self.login("owner1")
        self.assertNotContains(self.client.get("/garage/"), "Golf")

    def test_tc_07_04_old_consents_and_audit_deleted(self):
        old = timezone.now() - timedelta(days=3 * 365 + 1)
        org = Organization.objects.get(kind=Organization.Kind.SERVICE)
        golf = Vehicle.objects.get(vin=GOLF)
        old_consent = Consent.objects.create(vehicle=golf, grantee=org, scope="report_summary", purpose="старе", expires_at=old)
        old_event = log_event(AuditEvent.Action.LOGIN, AuditEvent.Result.SUCCESS, actor_label="old")
        AuditEvent.objects.filter(pk=old_event.pk).update(timestamp=old)
        self.run_cmd()
        self.assertFalse(Consent.objects.filter(pk=old_consent.pk).exists())
        self.assertFalse(AuditEvent.objects.filter(pk=old_event.pk).exists())
        self.assertEqual(Consent.objects.count(), 3)  # згоди з seed_demo лишилися

    def test_tc_07_05_retention_run_is_audited_with_stats(self):
        self.run_cmd()
        event = AuditEvent.objects.filter(action=AuditEvent.Action.RETENTION_RUN).get()
        self.assertEqual(event.details["telemetry_deleted"], 1)

    def test_tc_07_06_second_run_changes_nothing(self):
        self.make_old_report()
        self.run_cmd()
        self.run_cmd()
        last = AuditEvent.objects.filter(action=AuditEvent.Action.RETENTION_RUN).latest("pk")
        self.assertEqual(set(last.details.values()), {0})


class DefectRegressionTests(GovernanceTestCase):
    def test_def_01_role_denial_does_not_log_full_vin(self):
        self.login("mechanic1")
        self.client.get("/garage/JTDKB20U093123456/")
        event = AuditEvent.objects.order_by("-pk").first()
        self.assertEqual(event.action, AuditEvent.Action.ACCESS_DENIED)
        self.assertNotIn("JTDKB20U093123456", event.object_id)
        self.assertIn("JTD***********456", event.object_id)

    def test_def_02_invalid_vin_does_not_create_vehicle(self):
        before = Vehicle.objects.count()
        payload = build_simulated_payload(vin=GOLF, profile="healthy")
        payload["vin"] = "WVWZZZ1JZXW00000I"
        self.client.post("/api/v1/telemetry/", data=json.dumps(payload), content_type="application/json",
                         HTTP_X_STATION_KEY="station-demo-key-1")
        payload["vin"] = "ANOTHER-BAD"
        self.client.post("/api/v1/telemetry/", data=json.dumps(payload), content_type="application/json",
                         HTTP_X_STATION_KEY="station-demo-key-1")
        self.assertFalse(Vehicle.objects.filter(vin="WVWZZZ1JZXW00000I").exists())
        self.assertEqual(Vehicle.objects.count(), before + 1)  # один службовий запис для всіх невалідних VIN
        self.assertEqual(TestSession.objects.filter(status="rejected").count(), 2)

    def test_def_03_descriptions_are_human_readable(self):
        self.upload(profile="broken")
        descriptions = list(CriticalPoint.objects.values_list("description", flat=True))
        self.assertTrue(any(d.startswith("Гальмівні колодки, переднє ліве") for d in descriptions))
        self.assertFalse(any("brake_pad_mm" in d for d in descriptions))
