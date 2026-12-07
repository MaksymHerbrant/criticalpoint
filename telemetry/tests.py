import json
from datetime import timedelta
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import RequestFactory, TestCase
from django.utils import timezone

from core.models import (
    AuditEvent,
    CriticalPoint,
    Organization,
    Profile,
    Role,
    TelemetryReading,
    TestSession,
    Vehicle,
)
from telemetry.detection import detect_critical_points
from telemetry.quality import validate_telemetry_payload

User = get_user_model()


def _base_payload(now=None):
    now = now or timezone.now()
    started = (now - timedelta(minutes=5)).replace(microsecond=0)
    recorded = (now - timedelta(minutes=1)).replace(microsecond=0)
    return {
        "vin": "WVWZZZ1JZXW000001",
        "test_started_at": started.isoformat(),
        "operator_username": "operator1",
        "readings": [
            {
                "parameter": "brake_pad_mm",
                "position": "FL",
                "value": 2.5,
                "unit": "mm",
                "recorded_at": recorded.isoformat(),
            }
        ],
        "dtc_codes": ["C0035"],
    }


class QualityValidationTests(TestCase):
    def test_valid_payload_has_no_errors(self):
        self.assertEqual(validate_telemetry_payload(_base_payload()), [])

    def test_q1_invalid_vin(self):
        for bad_vin in ("SHORT", "WVWZZZ1JZXW00000I", "WVWZZZ1JZXW00000O", "WVWZZZ1JZXW00000Q"):
            payload = _base_payload()
            payload["vin"] = bad_vin
            errors = validate_telemetry_payload(payload)
            self.assertTrue(any(e.startswith("Q1:") for e in errors), f"Expected Q1 for {bad_vin}: {errors}")

    def test_q2_missing_required_and_empty_readings(self):
        payload = _base_payload()
        del payload["operator_username"]
        errors = validate_telemetry_payload(payload)
        self.assertTrue(any(e.startswith("Q2:") for e in errors))

        payload2 = _base_payload()
        payload2["readings"] = []
        errors2 = validate_telemetry_payload(payload2)
        self.assertTrue(any(e.startswith("Q2:") for e in errors2))

    def test_q3_unknown_parameter_and_wrong_unit(self):
        payload = _base_payload()
        payload["readings"][0]["parameter"] = "unknown_sensor"
        errors = validate_telemetry_payload(payload)
        self.assertTrue(any(e.startswith("Q3:") for e in errors))

        payload2 = _base_payload()
        payload2["readings"][0]["unit"] = "cm"
        errors2 = validate_telemetry_payload(payload2)
        self.assertTrue(any(e.startswith("Q3:") for e in errors2))

    def test_q4_value_out_of_range(self):
        payload = _base_payload()
        payload["readings"][0]["value"] = 25.0
        errors = validate_telemetry_payload(payload)
        self.assertTrue(any(e.startswith("Q4:") for e in errors))

    def test_q5_recorded_at_future_or_before_start(self):
        now = timezone.now().replace(microsecond=0)
        payload = _base_payload(now=now)
        payload["readings"][0]["recorded_at"] = (now + timedelta(minutes=10)).isoformat()
        errors = validate_telemetry_payload(payload, now=now)
        self.assertTrue(any(e.startswith("Q5:") for e in errors))

        payload2 = _base_payload(now=now)
        payload2["readings"][0]["recorded_at"] = (now - timedelta(minutes=20)).isoformat()
        errors2 = validate_telemetry_payload(payload2, now=now)
        self.assertTrue(any(e.startswith("Q5:") for e in errors2))

    def test_q6_invalid_position_for_tires_and_pads(self):
        payload = _base_payload()
        payload["readings"][0]["position"] = "CENTER"
        errors = validate_telemetry_payload(payload)
        self.assertTrue(any(e.startswith("Q6:") for e in errors))


class DetectionTests(TestCase):
    def test_healthy_readings_no_critical_points(self):
        readings = [
            {"parameter": "brake_pad_mm", "position": "FL", "value": 8.0},
            {"parameter": "tire_pressure_kpa", "position": "FL", "value": 230.0},
            {"parameter": "coolant_temp_c", "position": "", "value": 90.0},
        ]
        self.assertEqual(detect_critical_points(readings, []), [])

    def test_warning_and_critical_thresholds_and_dtc(self):
        readings = [
            {"parameter": "brake_pad_mm", "position": "FL", "value": 3.5},      # warning (<4)
            {"parameter": "brake_pad_mm", "position": "FR", "value": 2.5},      # critical (<3)
            {"parameter": "tire_pressure_kpa", "position": "RL", "value": 330}, # critical (>320)
            {"parameter": "battery_voltage_v", "position": "", "value": 12.0},  # warning (<12.2)
        ]
        findings = detect_critical_points(readings, ["P0420", "C0035", "B0010", "U0100"])
        self.assertEqual(len(findings), 8)
        by_param = {(f["parameter"], f["position"]): f["severity"] for f in findings}
        self.assertEqual(by_param[("brake_pad_mm", "FL")], "warning")
        self.assertEqual(by_param[("brake_pad_mm", "FR")], "critical")
        self.assertEqual(by_param[("tire_pressure_kpa", "RL")], "critical")
        self.assertEqual(by_param[("battery_voltage_v", "")], "warning")
        self.assertEqual(by_param[("P0420", "")], "warning")
        self.assertEqual(by_param[("U0100", "")], "warning")
        self.assertEqual(by_param[("C0035", "")], "critical")
        self.assertEqual(by_param[("B0010", "")], "critical")


class TelemetryApiTests(TestCase):
    def setUp(self):
        self.station = Organization.objects.create(
            name="Тестова станція «ТехТест Львів»",
            kind=Organization.Kind.TEST_STATION,
            api_key="station-demo-key-1",
        )
        self.other_station = Organization.objects.create(
            name="Інша станція",
            kind=Organization.Kind.TEST_STATION,
            api_key="station-demo-key-2",
        )
        self.service_org = Organization.objects.create(
            name="СТО «АвтоМайстер»",
            kind=Organization.Kind.SERVICE,
            api_key="not-a-station-key",
        )
        self.operator = User.objects.create_user(username="operator1", password="demo12345")
        Profile.objects.create(user=self.operator, role=Role.STATION_OPERATOR, organization=self.station)

        self.owner = User.objects.create_user(username="owner1", password="demo12345")
        Profile.objects.create(user=self.owner, role=Role.OWNER)

    def test_auth_401_missing_or_invalid_key_or_wrong_org_kind(self):
        payload = json.dumps(_base_payload())

        r1 = self.client.post("/api/v1/telemetry/", data=payload, content_type="application/json")
        self.assertEqual(r1.status_code, 401)

        r2 = self.client.post(
            "/api/v1/telemetry/",
            data=payload,
            content_type="application/json",
            HTTP_X_STATION_KEY="wrong-key",
        )
        self.assertEqual(r2.status_code, 401)

        r3 = self.client.post(
            "/api/v1/telemetry/",
            data=payload,
            content_type="application/json",
            HTTP_X_STATION_KEY="not-a-station-key",
        )
        self.assertEqual(r3.status_code, 401)

    def test_valid_packet_returns_201_creates_records_and_audit(self):
        payload = _base_payload()
        resp = self.client.post(
            "/api/v1/telemetry/",
            data=json.dumps(payload),
            content_type="application/json",
            HTTP_X_STATION_KEY=self.station.api_key,
        )
        self.assertEqual(resp.status_code, 201)
        data = resp.json()
        self.assertEqual(data["status"], "analyzed")
        self.assertEqual(data["critical_points"], 2)  # brake_pad_mm=2.5 + C0035

        vehicle = Vehicle.objects.get(vin="WVWZZZ1JZXW000001")
        self.assertIsNone(vehicle.owner)

        session = TestSession.objects.get(id=data["session_id"])
        self.assertEqual(session.status, TestSession.Status.ANALYZED)
        self.assertEqual(TelemetryReading.objects.filter(session=session).count(), 1)
        self.assertEqual(CriticalPoint.objects.filter(session=session).count(), 2)

        audit = AuditEvent.objects.get(action=AuditEvent.Action.TELEMETRY_UPLOAD)
        self.assertIsNone(audit.actor)
        self.assertEqual(audit.actor_label, self.station.name)
        self.assertEqual(audit.result, AuditEvent.Result.SUCCESS)

    def test_each_quality_rule_returns_422_and_logs_rejection(self):
        now = timezone.now().replace(microsecond=0)
        bad_cases = []

        # Q1
        p1 = _base_payload(now)
        p1["vin"] = "INVALID_VIN"
        bad_cases.append(("Q1", p1))

        # Q2
        p2 = _base_payload(now)
        p2["readings"] = []
        bad_cases.append(("Q2", p2))

        # Q3
        p3 = _base_payload(now)
        p3["readings"][0]["unit"] = "psi"
        bad_cases.append(("Q3", p3))

        # Q4
        p4 = _base_payload(now)
        p4["readings"][0]["value"] = 999.0
        bad_cases.append(("Q4", p4))

        # Q5
        p5 = _base_payload(now)
        p5["readings"][0]["recorded_at"] = (now + timedelta(hours=1)).isoformat()
        bad_cases.append(("Q5", p5))

        # Q6
        p6 = _base_payload(now)
        p6["readings"][0]["position"] = ""
        bad_cases.append(("Q6", p6))

        for rule, payload in bad_cases:
            resp = self.client.post(
                "/api/v1/telemetry/",
                data=json.dumps(payload),
                content_type="application/json",
                HTTP_X_STATION_KEY=self.station.api_key,
            )
            self.assertEqual(resp.status_code, 422, f"Expected 422 for {rule}")
            body = resp.json()
            self.assertEqual(body["status"], "rejected")
            self.assertTrue(any(e.startswith(f"{rule}:") for e in body["errors"]), f"{rule}: {body['errors']}")

        self.assertEqual(TestSession.objects.filter(status=TestSession.Status.REJECTED).count(), 6)
        self.assertEqual(AuditEvent.objects.filter(action=AuditEvent.Action.QUALITY_REJECT).count(), 6)

    def test_station_page_permissions_and_simulation(self):
        # Anonymous -> redirect to login
        resp_anon = self.client.get("/station/")
        self.assertEqual(resp_anon.status_code, 302)

        # Wrong role -> 403 + access_denied audit
        self.client.force_login(self.owner)
        resp_owner = self.client.get("/station/")
        self.assertEqual(resp_owner.status_code, 403)
        self.assertTrue(AuditEvent.objects.filter(action=AuditEvent.Action.ACCESS_DENIED).exists())

        # Create a session for another station to verify isolation
        v_other = Vehicle.objects.create(vin="WAUZZZ8V0HA000002", make="Audi", model="A3", year=2019)
        TestSession.objects.create(
            vehicle=v_other,
            station=self.other_station,
            started_at=timezone.now(),
            status=TestSession.Status.ANALYZED,
        )

        # Operator -> 200 and can run simulation (via RequestFactory to avoid Django 5.1/Py3.14 Client context copy bug)
        from telemetry.views import station_dashboard

        rf = RequestFactory()
        req_get = rf.get("/station/")
        req_get.user = self.operator
        resp_get = station_dashboard(req_get)
        self.assertEqual(resp_get.status_code, 200)
        self.assertNotIn(b"WAUZZZ8V0HA000002", resp_get.content)

        req_post = rf.post("/station/", {"vin": "WVWZZZ1JZXW000099", "profile": "broken"})
        req_post.user = self.operator
        resp_post = station_dashboard(req_post)
        self.assertEqual(resp_post.status_code, 200)
        self.assertIn(b"WVWZZZ1JZXW000099", resp_post.content)
        self.assertTrue(TestSession.objects.filter(vehicle__vin="WVWZZZ1JZXW000099", station=self.station).exists())

    def test_simulate_test_management_command(self):
        for profile, expected_http in [("healthy", "HTTP 201"), ("worn", "HTTP 201"), ("broken", "HTTP 201"), ("invalid", "HTTP 422")]:
            out = StringIO()
            call_command(
                "simulate_test",
                "--vin",
                "WVWZZZ1JZXW000077",
                "--profile",
                profile,
                "--station-key",
                self.station.api_key,
                stdout=out,
            )
            self.assertIn(expected_http, out.getvalue())
