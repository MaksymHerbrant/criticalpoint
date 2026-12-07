from django.conf import settings
from django.db import models
from django.utils import timezone

USER = settings.AUTH_USER_MODEL


class Role(models.TextChoices):
    OWNER = "owner", "Власник авто"
    STATION_OPERATOR = "station_operator", "Оператор тестової станції"
    MECHANIC = "service_mechanic", "Механік СТО"
    INSURER = "insurer", "Страховик"
    INSPECTOR = "inspector", "Інспектор"
    DG_ADMIN = "dg_admin", "Data Governance адміністратор"


class Organization(models.Model):
    class Kind(models.TextChoices):
        TEST_STATION = "test_station", "Тестова станція"
        SERVICE = "service", "СТО"
        INSURER = "insurer", "Страхова компанія"
        REGULATOR = "regulator", "Контролюючий орган"

    name = models.CharField(max_length=200)
    kind = models.CharField(max_length=20, choices=Kind.choices)
    api_key = models.CharField(max_length=64, unique=True, null=True, blank=True)

    def __str__(self):
        return self.name


class Profile(models.Model):
    user = models.OneToOneField(USER, on_delete=models.CASCADE, related_name="profile")
    role = models.CharField(max_length=20, choices=Role.choices)
    organization = models.ForeignKey(
        Organization, null=True, blank=True, on_delete=models.SET_NULL
    )


class Vehicle(models.Model):
    vin = models.CharField(max_length=64, unique=True)  # 17 символів; 64 — під хеш після анонімізації
    owner = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="vehicles"
    )
    make = models.CharField(max_length=50)
    model = models.CharField(max_length=50)
    year = models.PositiveSmallIntegerField()
    anonymized = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.make} {self.model} ({self.vin})"


class TestSession(models.Model):
    class Status(models.TextChoices):
        REJECTED = "rejected", "Відхилено: якість даних"
        ANALYZED = "analyzed", "Проаналізовано"

    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name="tests")
    station = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="tests")
    operator = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL)
    started_at = models.DateTimeField()
    received_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=10, choices=Status.choices)
    quality_errors = models.JSONField(default=list, blank=True)
    dtc_codes = models.JSONField(default=list, blank=True)
    classification = models.CharField(max_length=20, default="confidential", editable=False)

    class Meta:
        ordering = ["-started_at"]


class TelemetryReading(models.Model):
    session = models.ForeignKey(TestSession, on_delete=models.CASCADE, related_name="readings")
    parameter = models.CharField(max_length=40)
    position = models.CharField(max_length=4, blank=True)
    value = models.FloatField()
    unit = models.CharField(max_length=10)
    recorded_at = models.DateTimeField()


class CriticalPoint(models.Model):
    class Severity(models.TextChoices):
        WARNING = "warning", "Попередження"
        CRITICAL = "critical", "Критично"

    session = models.ForeignKey(
        TestSession, on_delete=models.CASCADE, related_name="critical_points"
    )
    component = models.CharField(max_length=50)
    parameter = models.CharField(max_length=40)
    position = models.CharField(max_length=4, blank=True)
    value = models.FloatField(null=True, blank=True)  # null для кодів DTC
    threshold = models.CharField(max_length=50)
    severity = models.CharField(max_length=10, choices=Severity.choices)
    description = models.TextField()


class Consent(models.Model):
    class Scope(models.TextChoices):
        REPORT_SUMMARY = "report_summary", "Підсумок звіту"
        FULL_HISTORY = "full_history", "Повна історія тестів і телеметрія"

    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name="consents")
    grantee = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="consents")
    scope = models.CharField(max_length=20, choices=Scope.choices)
    purpose = models.CharField(max_length=200)
    granted_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)

    def is_active(self):
        return self.revoked_at is None and self.expires_at > timezone.now()


class DataRequest(models.Model):
    class Status(models.TextChoices):
        APPROVED = "approved", "Дозволено"
        DENIED = "denied", "Відхилено"

    requester = models.ForeignKey(USER, on_delete=models.CASCADE, related_name="data_requests")
    organization = models.ForeignKey(
        Organization, null=True, blank=True, on_delete=models.SET_NULL
    )
    vin_requested = models.CharField(max_length=17)
    vehicle = models.ForeignKey(Vehicle, null=True, blank=True, on_delete=models.SET_NULL)
    scope = models.CharField(max_length=20, choices=Consent.Scope.choices)
    purpose = models.CharField(max_length=200)
    status = models.CharField(max_length=10, choices=Status.choices)
    denial_reason = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class AuditEvent(models.Model):
    class Action(models.TextChoices):
        LOGIN = "login", "Вхід"
        LOGIN_FAILED = "login_failed", "Невдалий вхід"
        TELEMETRY_UPLOAD = "telemetry_upload", "Передача телеметрії"
        QUALITY_REJECT = "quality_reject", "Відхилено через якість"
        REPORT_VIEW = "report_view", "Перегляд звіту"
        DATA_REQUEST = "data_request", "Запит даних"
        ACCESS_DENIED = "access_denied", "Доступ заборонено"
        CONSENT_GRANT = "consent_grant", "Надано згоду"
        CONSENT_REVOKE = "consent_revoke", "Відкликано згоду"
        RETENTION_RUN = "retention_run", "Застосовано політику зберігання"

    class Result(models.TextChoices):
        SUCCESS = "success", "Успіх"
        DENIED = "denied", "Відмова"
        ERROR = "error", "Помилка"

    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)
    actor = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL)
    actor_label = models.CharField(max_length=150, blank=True)
    actor_role = models.CharField(max_length=20, blank=True)
    action = models.CharField(max_length=20, choices=Action.choices)
    object_type = models.CharField(max_length=30, blank=True)
    object_id = models.CharField(max_length=40, blank=True)
    result = models.CharField(max_length=10, choices=Result.choices)
    details = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-timestamp"]
