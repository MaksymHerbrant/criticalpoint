import re

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase

from core.models import AuditEvent, Consent, Organization, Profile, Role, Vehicle

from .views import ROLE_HOME

User = get_user_model()
PASSWORD = "s3cret-pass"


def make_user(username, role=None):
    user = User.objects.create_user(username=username, password=PASSWORD)
    if role:
        Profile.objects.create(user=user, role=role)
    return user


class LoginTests(TestCase):
    """UC-01 «Увійти в систему»: основний, альтернативний і виключний сценарії."""

    def test_login_page_renders(self):
        response = self.client.get("/accounts/login/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Вхід у CriticalPoint")

    def test_successful_login_redirects_home_and_is_audited(self):
        user = make_user("owner1", Role.OWNER)
        response = self.client.post("/accounts/login/", {"username": "owner1", "password": PASSWORD})
        self.assertRedirects(response, "/", fetch_redirect_response=False)
        event = AuditEvent.objects.get(action=AuditEvent.Action.LOGIN)
        self.assertEqual(event.actor, user)
        self.assertEqual(event.actor_role, Role.OWNER)
        self.assertEqual(event.result, AuditEvent.Result.SUCCESS)

    def test_wrong_password_shows_error_and_is_audited_without_password(self):
        make_user("owner1", Role.OWNER)
        response = self.client.post("/accounts/login/", {"username": "owner1", "password": "wrong"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Неправильний логін або пароль")
        event = AuditEvent.objects.get(action=AuditEvent.Action.LOGIN_FAILED)
        self.assertEqual(event.actor_label, "owner1")
        self.assertEqual(event.result, AuditEvent.Result.DENIED)
        self.assertNotIn("wrong", str(event.details))

    def test_logout_requires_post_and_ends_session(self):
        make_user("owner1", Role.OWNER)
        self.client.login(username="owner1", password=PASSWORD)
        response = self.client.post("/accounts/logout/")
        self.assertRedirects(response, "/accounts/login/", fetch_redirect_response=False)
        response = self.client.get("/")
        self.assertRedirects(response, "/accounts/login/?next=/", fetch_redirect_response=False)


class HomeRedirectTests(TestCase):
    def test_anonymous_user_is_sent_to_login(self):
        response = self.client.get("/")
        self.assertRedirects(response, "/accounts/login/?next=/", fetch_redirect_response=False)

    def test_each_role_lands_on_its_page(self):
        for role, url in ROLE_HOME.items():
            with self.subTest(role=role):
                make_user(f"user_{role}", role)
                self.client.login(username=f"user_{role}", password=PASSWORD)
                response = self.client.get("/")
                self.assertRedirects(response, url, fetch_redirect_response=False)
                self.client.logout()

    def test_every_role_has_a_home_page(self):
        self.assertEqual(set(ROLE_HOME), set(Role.values))

    def test_user_without_role_gets_403(self):
        make_user("nobody")
        self.client.login(username="nobody", password=PASSWORD)
        response = self.client.get("/")
        self.assertEqual(response.status_code, 403)
        self.assertContains(response, "не призначено роль", status_code=403)

    def test_superuser_without_role_goes_to_admin(self):
        User.objects.create_superuser("root", "root@example.com", PASSWORD)
        self.client.login(username="root", password=PASSWORD)
        self.assertRedirects(self.client.get("/"), "/admin/", fetch_redirect_response=False)


class SeedDemoTests(TestCase):
    VIN_RE = re.compile(r"^[A-HJ-NPR-Z0-9]{17}$")  # правило якості Q1

    def test_seed_creates_passport_data(self):
        call_command("seed_demo", verbosity=0)
        self.assertEqual(User.objects.count(), 7)
        self.assertEqual(Organization.objects.count(), 4)
        self.assertEqual(Vehicle.objects.count(), 4)
        self.assertEqual(Consent.objects.count(), 3)
        station = Organization.objects.get(kind=Organization.Kind.TEST_STATION)
        self.assertEqual(station.api_key, "station-demo-key-1")
        self.assertEqual(User.objects.get(username="mechanic1").profile.organization.kind, Organization.Kind.SERVICE)
        self.assertTrue(self.client.login(username="dgadmin1", password="demo12345"))

    def test_seed_vins_pass_quality_rule_q1(self):
        call_command("seed_demo", verbosity=0)
        for vin in Vehicle.objects.values_list("vin", flat=True):
            self.assertRegex(vin, self.VIN_RE)

    def test_seed_has_one_revoked_and_two_active_consents(self):
        call_command("seed_demo", verbosity=0)
        active = [c for c in Consent.objects.all() if c.is_active()]
        self.assertEqual(len(active), 2)
        self.assertEqual(Consent.objects.filter(revoked_at__isnull=False).count(), 1)

    def test_seed_is_idempotent(self):
        call_command("seed_demo", verbosity=0)
        call_command("seed_demo", verbosity=0)
        self.assertEqual(User.objects.count(), 7)
        self.assertEqual(Profile.objects.count(), 7)
        self.assertEqual(Vehicle.objects.count(), 4)
        self.assertEqual(Consent.objects.count(), 3)
