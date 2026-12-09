"""Прогін тест-кейсів із docs/ostap/01_test_cases.md (власник: Остап Боднар, QA).

    python manage.py qa_acceptance              # усі кейси
    python manage.py qa_acceptance --uc UC-05   # кейси одного прецеденту
    python manage.py qa_acceptance --markdown   # рядки для протоколу прогону

Кроки виконуються через HTTP-запити до сторінок і API (вхід через форму, cookie
сесії), як у браузері. Перед прогоном команда сама запускає seed_demo і створює
потрібні тести авто, а все разом виконує в одній транзакції, яку в кінці
відкочує: після прогону в базі нічого не змінюється, тож команду можна
запускати і на спільній БД у день інтеграції.

Кейс отримує статус BLOCKED, якщо потрібної сторінки ще немає (HTTP 404), —
так позначаються UC-04, UC-06 і UC-07, доки їх не змерджено. Щоб додати
перевірку, напишіть функцію з декоратором @case(...) — див. приклади нижче.
"""
import json
import re
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.test import Client
from django.test.utils import setup_test_environment
from django.utils import timezone

from core.models import AuditEvent, Consent, Organization, TestSession, Vehicle
from telemetry.simulator import build_simulated_payload

PASSWORD = "demo12345"
STATION_KEY = "station-demo-key-1"
GOLF = "WVWZZZ1JZXW000001"
MEGANE = "VF1RFB00X56123456"
PRIUS = "JTDKB20U093123456"
BMW = "WBA3A5C51DF123456"

CASES = []


class Blocked(Exception):
    """Модуль, потрібний для кейсу, ще не реалізовано."""


class Failed(Exception):
    """Фактичний результат не збігся з очікуваним."""


def case(tc_id, uc, requires=()):
    """Реєструє перевірку. requires — URL, які мають існувати, інакше кейс BLOCKED."""
    def register(func):
        CASES.append({"id": tc_id, "uc": uc, "requires": tuple(requires), "func": func})
        return func
    return register


def check(condition, actual):
    """actual описує результат; при провалі позначаємо, що це не справдилося."""
    if not condition:
        raise Failed(f"не справдилося (очікувалось / зафіксовано): {actual}")
    return actual


# ---------------------------------------------------------------- допоміжне

class Ctx:
    """Спільний стан прогону: id тестів авто, створених під час підготовки."""

    def __init__(self):
        self.sessions = {}

    @staticmethod
    def login(username, password=PASSWORD):
        client = Client()
        response = client.post("/accounts/login/", {"username": username, "password": password})
        return client, response

    @staticmethod
    def last_event():
        return AuditEvent.objects.order_by("-pk").first()

    @staticmethod
    def api(body, key=STATION_KEY):
        headers = {"HTTP_X_STATION_KEY": key} if key else {}
        return Client().post(
            "/api/v1/telemetry/", data=json.dumps(body), content_type="application/json", **headers
        )

    @staticmethod
    def payload(vin=GOLF, readings=None, dtc=None, started=None):
        now = timezone.now()
        started = started or now - timedelta(minutes=5)
        return {
            "vin": vin,
            "test_started_at": started.isoformat(),
            "operator_username": "operator1",
            "readings": readings if readings is not None else [Ctx.reading("brake_pad_mm", 8.0, "mm", "FL")],
            "dtc_codes": dtc or [],
        }

    @staticmethod
    def reading(param, value, unit, position="", minutes_ago=1):
        return {
            "parameter": param,
            "position": position,
            "value": value,
            "unit": unit,
            "recorded_at": (timezone.now() - timedelta(minutes=minutes_ago)).isoformat(),
        }

    def prepare(self):
        """Демо-дані + тести Golf: справний, зламаний, відхилений через Q4 (40 днів тому)."""
        call_command("seed_demo", verbosity=0)
        for name, profile in (("healthy", "healthy"), ("broken", "broken")):
            response = self.api(build_simulated_payload(vin=GOLF, profile=profile))
            if response.status_code != 201:
                raise CommandError(f"Не вдалося створити тест «{profile}»: HTTP {response.status_code}")
            self.sessions[name] = response.json()["session_id"]
        started = timezone.now() - timedelta(days=40)
        old = self.payload(started=started, readings=[{
            "parameter": "brake_pad_mm", "position": "FL", "value": 25.0, "unit": "mm",
            "recorded_at": (started + timedelta(minutes=2)).isoformat(),
        }])
        self.api(old)
        self.sessions["rejected_q4"] = self.last_event().object_id


def _strip_csrf(content):
    return re.sub(r'name="csrfmiddlewaretoken" value="[^"]+"', "", content.decode())


# ---------------------------------------------------------------- UC-01

@case("TC-01-01", "UC-01")
def tc_01_01(ctx):
    client, response = ctx.login("operator1")
    home = client.get("/").url
    event = AuditEvent.objects.filter(action="login").order_by("-pk").first()
    return check(
        response.status_code == 302 and home == "/station/" and event.actor_label == "operator1"
        and event.result == "success",
        f"→ {home}; аудит login/{event.result}",
    )


@case("TC-01-02", "UC-01")
def tc_01_02(ctx):
    expected = {
        "owner1": "/garage/", "operator1": "/station/", "mechanic1": "/exchange/requests/",
        "insurer1": "/exchange/requests/", "inspector1": "/exchange/requests/", "dgadmin1": "/governance/audit/",
    }
    actual = {user: ctx.login(user)[0].get("/").url for user in expected}
    return check(actual == expected, "; ".join(f"{u} → {url}" for u, url in actual.items()))


@case("TC-01-03", "UC-01")
def tc_01_03(ctx):
    client, response = ctx.login("owner1", "wrong-pass")
    event = ctx.last_event()
    leaked = "wrong-pass" in json.dumps(event.details) + event.actor_label
    return check(
        response.status_code == 200 and "Неправильний логін або пароль" in response.content.decode()
        and "_auth_user_id" not in client.session and event.action == "login_failed" and not leaked,
        f"HTTP {response.status_code}, сесії немає, аудит {event.action}/{event.result}, пароль у журналі: {leaked}",
    )


@case("TC-01-04", "UC-01")
def tc_01_04(ctx):
    client = Client()
    first = client.get("/garage/")
    second = client.post(first.url, {"username": "owner1", "password": PASSWORD})
    return check(
        first.url == "/accounts/login/?next=/garage/" and second.url == "/garage/",
        f"{first.url}; після входу → {second.url}",
    )


@case("TC-01-05", "UC-01")
def tc_01_05(ctx):
    client, _ = ctx.login("owner1")
    get = client.get("/accounts/logout/")
    post = client.post("/accounts/logout/")
    after = client.get("/garage/")
    return check(
        get.status_code == 405 and post.status_code == 302 and after.status_code == 302,
        f"GET → {get.status_code}; POST → {post.status_code}; /garage/ після виходу → {after.status_code}",
    )


@case("TC-01-06", "UC-01")
def tc_01_06(ctx):
    get_user_model().objects.create_user("qa_no_role", password=PASSWORD)
    client, _ = ctx.login("qa_no_role")
    response = client.get("/")
    return check(
        response.status_code == 403 and "Доступ ще не налаштовано" in response.content.decode(),
        f"HTTP {response.status_code}",
    )


# ---------------------------------------------------------------- UC-02

@case("TC-02-01", "UC-02")
def tc_02_01(ctx):
    response = ctx.api(ctx.payload(
        readings=[ctx.reading("brake_pad_mm", 2.1, "mm", "FL"), ctx.reading("coolant_temp_c", 90, "°C")],
        dtc=["C0035"],
    ))
    body = response.json()
    event = ctx.last_event()
    session = TestSession.objects.filter(pk=body.get("session_id")).first()
    return check(
        response.status_code == 201 and body.get("critical_points") == 2 and session.status == "analyzed"
        and session.readings.count() == 2 and event.action == "telemetry_upload",
        f"HTTP {response.status_code} {body}; аудит {event.action} від «{event.actor_label}»",
    )


@case("TC-02-02", "UC-02")
def tc_02_02(ctx):
    client, _ = ctx.login("operator1")
    response = client.post("/station/", {"vin": GOLF, "profile": "worn"})
    text = response.content.decode()
    return check(
        response.status_code == 200 and "Успіх (HTTP 201" in text and "P0420" in text,
        f"HTTP {response.status_code}; «Успіх (HTTP 201)», новий тест із P0420",
    )


@case("TC-02-03", "UC-02")
def tc_02_03(ctx):
    before = TestSession.objects.count()
    wrong = ctx.api(ctx.payload(), key="wrong-key")
    missing = ctx.api(ctx.payload(), key="")
    created = TestSession.objects.count() - before
    return check(
        wrong.status_code == 401 and missing.status_code == 401 and created == 0,
        f"хибний ключ → {wrong.status_code}, без ключа → {missing.status_code}; нових тестів {created}",
    )


def _expect_rejected(ctx, body, rule):
    response = ctx.api(body)
    errors = response.json().get("errors", [])
    event = ctx.last_event()
    status = TestSession.objects.filter(pk=event.object_id).values_list("status", flat=True).first()
    return check(
        response.status_code == 422 and any(e.startswith(rule) for e in errors)
        and event.action == "quality_reject" and status == "rejected",
        f"HTTP {response.status_code}; {'; '.join(errors)[:150]}; тест {status}; аудит {event.action}",
    )


@case("TC-02-04", "UC-02")
def tc_02_04(ctx):
    return _expect_rejected(ctx, ctx.payload(vin="WVWZZZ1JZXW00000I"), "Q1")


@case("TC-02-05", "UC-02")
def tc_02_05(ctx):
    return _expect_rejected(ctx, ctx.payload(readings=[]), "Q2")


@case("TC-02-06", "UC-02")
def tc_02_06(ctx):
    return _expect_rejected(ctx, ctx.payload(readings=[
        ctx.reading("brake_pad_mm", 5, "cm", "FL"), ctx.reading("oil_level", 1, "l"),
    ]), "Q3")


@case("TC-02-07", "UC-02")
def tc_02_07(ctx):
    return _expect_rejected(ctx, ctx.payload(readings=[ctx.reading("brake_pad_mm", 25.0, "mm", "FL")]), "Q4")


@case("TC-02-08", "UC-02")
def tc_02_08(ctx):
    return _expect_rejected(ctx, ctx.payload(readings=[
        ctx.reading("battery_voltage_v", 12.6, "V", minutes_ago=-60),
    ]), "Q5")


@case("TC-02-09", "UC-02")
def tc_02_09(ctx):
    return _expect_rejected(ctx, ctx.payload(readings=[ctx.reading("tire_pressure_kpa", 230, "kPa", "CENTER")]), "Q6")


@case("TC-02-10", "UC-02")
def tc_02_10(ctx):
    response = ctx.api(ctx.payload(readings=[
        ctx.reading("brake_pad_mm", 4.0, "mm", "FL"), ctx.reading("brake_pad_mm", 3.0, "mm", "FR"),
        ctx.reading("brake_pad_mm", 2.99, "mm", "RL"), ctx.reading("tire_tread_mm", 1.6, "mm", "FL"),
        ctx.reading("tire_pressure_kpa", 280, "kPa", "FL"), ctx.reading("tire_pressure_kpa", 320.5, "kPa", "FR"),
    ]))
    session = TestSession.objects.get(pk=response.json()["session_id"])
    actual = {(cp.parameter, cp.position): cp.severity for cp in session.critical_points.all()}
    expected = {
        ("brake_pad_mm", "FR"): "warning", ("brake_pad_mm", "RL"): "critical",
        ("tire_tread_mm", "FL"): "warning", ("tire_pressure_kpa", "FR"): "critical",
    }
    return check(actual == expected, "; ".join(f"{p} {pos} = {s}" for (p, pos), s in sorted(actual.items())))


@case("TC-02-11", "UC-02")
def tc_02_11(ctx):
    response = ctx.api(ctx.payload(dtc=["P0420", "U0100", "C0035", "B0010"]))
    session = TestSession.objects.get(pk=response.json()["session_id"])
    actual = {cp.parameter: cp.severity for cp in session.critical_points.all()}
    expected = {"P0420": "warning", "U0100": "warning", "C0035": "critical", "B0010": "critical"}
    return check(actual == expected, ", ".join(f"{k} = {v}" for k, v in sorted(actual.items())))


@case("TC-02-12", "UC-02")
def tc_02_12(ctx):
    client, _ = ctx.login("owner1")
    response = client.get("/station/")
    event = ctx.last_event()
    return check(
        response.status_code == 403 and event.action == "access_denied" and event.actor_label == "owner1",
        f"HTTP {response.status_code}; аудит {event.action}/{event.result}",
    )


# ---------------------------------------------------------------- UC-03

@case("TC-03-01", "UC-03")
def tc_03_01(ctx):
    client, _ = ctx.login("owner1")
    text = client.get("/garage/").content.decode()
    return check(
        GOLF in text and MEGANE in text and PRIUS not in text and BMW not in text,
        "Golf і Megane є; Prius і BMW (owner2) відсутні",
    )


@case("TC-03-02", "UC-03")
def tc_03_02(ctx):
    client, _ = ctx.login("owner1")
    response = client.get(f"/garage/{GOLF}/")
    tests = response.context["tests"]
    keys = [(t.started_at, t.pk) for t in tests]
    return check(
        response.status_code == 200 and keys == sorted(keys, reverse=True) and len(tests) >= 3
        and "Дані відхилено" in response.content.decode(),
        f"HTTP {response.status_code}; тестів {len(tests)}, від найновішого; є «Дані відхилено»",
    )


@case("TC-03-03", "UC-03")
def tc_03_03(ctx):
    client, _ = ctx.login("owner1")
    session_id = ctx.sessions["broken"]
    response = client.get(f"/garage/report/{session_id}/")
    text = response.content.decode()
    event = ctx.last_event()
    return check(
        response.status_code == 200 and response.context["verdict"]["key"] == "critical"
        and 'id="chart-data"' in text and "report_chart.js" in text
        and event.action == "report_view" and event.object_id == str(session_id),
        f"«{response.context['verdict']['title']}», критичних {response.context['critical_count']}, "
        f"графіків {len(response.context['groups'])}; аудит {event.action} #{event.object_id}",
    )


@case("TC-03-04", "UC-03")
def tc_03_04(ctx):
    client, _ = ctx.login("owner1")
    response = client.get(f"/garage/report/{ctx.sessions['healthy']}/")
    return check(
        response.context["verdict"]["key"] == "ok" and "Критичних точок не виявлено" in response.content.decode(),
        f"«{response.context['verdict']['title']}», «Критичних точок не виявлено»",
    )


@case("TC-03-05", "UC-03")
def tc_03_05(ctx):
    client, _ = ctx.login("owner1")
    text = client.get(f"/garage/report/{ctx.sessions['rejected_q4']}/").content.decode()
    return check(
        "Чому дані відхилено" in text and "Q4" in text and "report_chart.js" not in text,
        "«Дані відхилено», помилки якості показано, графіка немає",
    )


@case("TC-03-06", "UC-03")
def tc_03_06(ctx):
    prius_test = ctx.api(ctx.payload(vin=PRIUS)).json()["session_id"]
    views_before = AuditEvent.objects.filter(action="report_view").count()
    client, _ = ctx.login("owner1")
    response = client.get(f"/garage/report/{prius_test}/")
    event = ctx.last_event()
    return check(
        response.status_code == 403 and event.action == "access_denied"
        and AuditEvent.objects.filter(action="report_view").count() == views_before,
        f"HTTP {response.status_code}; аудит {event.action} ({event.details.get('reason')}); report_view не записано",
    )


@case("TC-03-07", "UC-03")
def tc_03_07(ctx):
    client, _ = ctx.login("owner1")
    foreign = client.get(f"/garage/{BMW}/")
    event = ctx.last_event()
    unknown = client.get("/garage/AAAAAAAAAAAAAAAAA/")
    same = _strip_csrf(foreign.content) == _strip_csrf(unknown.content)
    return check(
        foreign.status_code == unknown.status_code == 403 and same and BMW not in json.dumps(event.details),
        f"чуже авто → {foreign.status_code}, неіснуючий VIN → {unknown.status_code}, сторінки однакові: {same}; "
        f"у журналі {event.details.get('vin')}",
    )


@case("TC-03-08", "UC-03")
def tc_03_08(ctx):
    client, _ = ctx.login("mechanic1")
    response = client.get("/garage/")
    event = ctx.last_event()
    return check(
        response.status_code == 403 and event.action == "access_denied",
        f"HTTP {response.status_code}; аудит {event.action}",
    )


# ---------------------------------------------------------------- UC-04 (exchange, Вагурак М.)

@case("TC-04-12", "UC-04", requires=["/exchange/request/"])
def tc_04_12(ctx):
    client, _ = ctx.login("owner1")
    response = client.get("/exchange/request/")
    event = ctx.last_event()
    return check(
        response.status_code == 403 and event.action == "access_denied",
        f"owner1 → /exchange/request/: HTTP {response.status_code}; аудит {event.action}",
    )


# ---------------------------------------------------------------- UC-05

def _consents_url(vin=MEGANE):
    return f"/garage/{vin}/consents/"


def _future(days=180):
    return (timezone.localdate() + timedelta(days=days)).isoformat()


def _grant(client, grantee, scope="full_history", purpose="Заміна колодок", expires_on=None, vin=MEGANE):
    return client.post(_consents_url(vin), {
        "action": "grant", "grantee": grantee.pk, "scope": scope,
        "purpose": purpose, "expires_on": expires_on or _future(),
    })


def _org(kind):
    return Organization.objects.get(kind=kind)


@case("TC-05-01", "UC-05")
def tc_05_01(ctx):
    client, _ = ctx.login("owner1")
    response = _grant(client, _org("service"))
    consent = Consent.objects.filter(vehicle__vin=MEGANE).order_by("-pk").first()
    event = ctx.last_event()
    return check(
        response.status_code == 302 and consent.is_active() and event.action == "consent_grant",
        f"згода #{consent.pk} активна до {timezone.localtime(consent.expires_at):%d.%m.%Y}; аудит {event.action}",
    )


@case("TC-05-02", "UC-05")
def tc_05_02(ctx):
    client, _ = ctx.login("owner1")
    _grant(client, _org("service"), purpose="Для відкликання")
    consent = Consent.objects.filter(vehicle__vin=MEGANE, revoked_at__isnull=True).order_by("-pk").first()
    client.post(_consents_url(), {"action": "revoke", "consent_id": consent.pk})
    consent.refresh_from_db()
    event = ctx.last_event()
    page = client.get(_consents_url()).content.decode()
    return check(
        consent.revoked_at is not None and event.action == "consent_revoke" and "Відкликано" in page,
        f"revoked_at заповнено; у списку «Відкликано»; аудит {event.action}",
    )


@case("TC-05-03", "UC-05")
def tc_05_03(ctx):
    client, _ = ctx.login("owner1")
    before = Consent.objects.count()
    today = _grant(client, _org("insurer"), expires_on=timezone.localdate().isoformat())
    past = _grant(client, _org("insurer"), expires_on="2020-01-01")
    message = "Дата завершення має бути пізніше за сьогодні"
    return check(
        message in today.content.decode() and message in past.content.decode() and Consent.objects.count() == before,
        f"сьогодні і 01.01.2020 → «{message}»; згоду не створено",
    )


@case("TC-05-04", "UC-05")
def tc_05_04(ctx):
    client, _ = ctx.login("owner1")
    before = Consent.objects.count()
    response = _grant(client, _org("insurer"), purpose="")
    return check(
        "Вкажіть мету" in response.content.decode() and Consent.objects.count() == before,
        "«Вкажіть мету надання доступу.»; згоду не створено",
    )


@case("TC-05-05", "UC-05")
def tc_05_05(ctx):
    client, _ = ctx.login("owner1")
    insurer = _org("insurer")
    _grant(client, insurer, scope="report_summary", purpose="КАСКО")
    response = _grant(client, insurer, scope="report_summary", purpose="КАСКО 2")
    active = sum(1 for c in Consent.objects.filter(vehicle__vin=MEGANE, grantee=insurer, scope="report_summary")
                 if c.is_active())
    return check(
        "уже має активну згоду" in response.content.decode() and active == 1,
        f"повтор → помилка; активних згод: {active}",
    )


@case("TC-05-06", "UC-05")
def tc_05_06(ctx):
    client, _ = ctx.login("owner1")
    page = client.get(_consents_url())
    names = [org.name for org in page.context["form"].fields["grantee"].queryset]
    forged = _grant(client, _org("regulator"), scope="report_summary")
    hidden = _org("test_station").name not in names and _org("regulator").name not in names
    return check(
        hidden and "не можна надати згоду" in forged.content.decode(),
        f"у списку: {', '.join(names)}; підміна на контролюючий орган → помилка",
    )


@case("TC-05-07", "UC-05")
def tc_05_07(ctx):
    client, _ = ctx.login("owner1")
    golf_consent = Consent.objects.filter(vehicle__vin=GOLF, revoked_at__isnull=True).first()
    prius_consent = Consent.objects.filter(vehicle__vin=PRIUS).first()
    first = client.post(_consents_url(), {"action": "revoke", "consent_id": golf_consent.pk})
    second = client.post(_consents_url(), {"action": "revoke", "consent_id": prius_consent.pk})
    golf_consent.refresh_from_db()
    return check(
        first.status_code == second.status_code == 404 and golf_consent.revoked_at is None,
        f"згода Golf → {first.status_code}; згода Prius (owner2) → {second.status_code}; згоди не змінено",
    )


@case("TC-05-08", "UC-05")
def tc_05_08(ctx):
    Consent.objects.create(
        vehicle=Vehicle.objects.get(vin=MEGANE), grantee=_org("service"), scope="report_summary",
        purpose="Старий огляд", expires_at=timezone.now() - timedelta(days=2),
    )
    client, _ = ctx.login("owner1")
    page = client.get(_consents_url())
    return check(
        "Термін минув" in page.content.decode() and all(c.is_active() for c in page.context["active_consents"]),
        "прострочена згода — у «Завершені й відкликані», стан «Термін минув»",
    )


# ---------------------------------------------------------------- UC-06 / UC-07 (governance, Вагурак М.)

@case("TC-06-05", "UC-06", requires=["/governance/audit/"])
def tc_06_05(ctx):
    client, _ = ctx.login("mechanic1")
    response = client.get("/governance/audit/")
    event = ctx.last_event()
    return check(
        response.status_code == 403 and event.action == "access_denied",
        f"mechanic1 → /governance/audit/: HTTP {response.status_code}; аудит {event.action}",
    )


# ---------------------------------------------------------------- запуск

class _Rollback(Exception):
    pass


def _missing_urls(urls):
    """URL вважається відсутнім, якщо навіть DG-адмін отримує на нього 404."""
    if not urls:
        return []
    client, _ = Ctx.login("dgadmin1")
    return [url for url in urls if client.get(url).status_code == 404]


class Command(BaseCommand):
    help = "Проганяє тест-кейси з docs/ostap/01_test_cases.md і відкочує всі зміни в БД."

    def add_arguments(self, parser):
        parser.add_argument("--uc", help="Лише кейси одного прецеденту, напр. UC-03.")
        parser.add_argument("--markdown", action="store_true", help="Вивести рядки таблиці для протоколу.")

    def handle(self, *args, **options):
        try:
            setup_test_environment()  # щоб у відповідях був response.context
        except RuntimeError:
            pass  # уже налаштовано (запуск із тестів)
        selected = [c for c in CASES if not options["uc"] or c["uc"] == options["uc"].upper()]
        if not selected:
            raise CommandError(f"Немає кейсів для {options['uc']}.")

        results = []
        try:
            with transaction.atomic():
                ctx = Ctx()
                ctx.prepare()
                for item in selected:
                    results.append(self._run(ctx, item))
                raise _Rollback
        except _Rollback:
            pass

        self._report(results, options["markdown"])
        failed = [r for r in results if r[1] in ("FAIL", "ERROR")]
        if failed:
            raise CommandError(f"Не пройдено: {', '.join(r[0] for r in failed)}")

    @staticmethod
    def _run(ctx, item):
        try:
            with transaction.atomic():
                missing = _missing_urls(item["requires"])
                if missing:
                    raise Blocked(f"немає {', '.join(missing)} (модуль ще не змерджено)")
                return item["id"], "PASS", item["func"](ctx)
        except Blocked as exc:
            return item["id"], "BLOCKED", str(exc)
        except Failed as exc:
            return item["id"], "FAIL", str(exc)
        except Exception as exc:  # noqa: BLE001 — кейс не повинен зупиняти весь прогін
            return item["id"], "ERROR", f"{type(exc).__name__}: {exc}"

    def _report(self, results, markdown):
        labels = {"PASS": "Пройдено", "FAIL": "Не пройдено", "BLOCKED": "Заблоковано", "ERROR": "Помилка"}
        styles = {"PASS": self.style.SUCCESS, "FAIL": self.style.ERROR,
                  "ERROR": self.style.ERROR, "BLOCKED": self.style.WARNING}
        for tc_id, status, actual in results:
            if markdown:
                self.stdout.write(f"| {tc_id} | {actual.replace('|', '/')} | {labels[status]} |")
            else:
                self.stdout.write(f"{styles[status](f'{status:<8}')} {tc_id}  {actual}")
        counts = {s: sum(1 for r in results if r[1] == s) for s in labels}
        self.stdout.write(
            f"\nКейсів: {len(results)}. Пройдено {counts['PASS']}, не пройдено {counts['FAIL']}, "
            f"помилок {counts['ERROR']}, заблоковано {counts['BLOCKED']}. Зміни в БД відкочено."
        )
