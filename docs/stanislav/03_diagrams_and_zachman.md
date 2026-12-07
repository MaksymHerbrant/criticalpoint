# Діаграми та Матриця Захмана (узгоджені з Паспортом проєкту)

## 1. Звірка з Паспортом проєкту: що було оновлено

Під час узгодження попередніх діаграм із фінальним Паспортом проєкту (`core/models.py`, API-контракт, архітектура Django + Supabase):
1. **Модель даних (`Class Diagram`):**
   - Усі сутності та назви полів приведені у точну відповідність до `core/models.py`: `Organization` (`kind`, `api_key`), `Profile` (`role`, `organization`), `Vehicle` (`vin` до 64 символів під SHA-256, `owner`, `anonymized`), `TestSession` (`status`: `rejected`/`analyzed`, `quality_errors`, `dtc_codes`, `classification="confidential"`), `TelemetryReading`, `CriticalPoint` (`value` nullable для DTC, `severity`: `warning`/`critical`), `Consent` (`scope`: `report_summary`/`full_history`, `revoked_at`, `is_active()`), `DataRequest`, `AuditEvent` (`actor_label`, `actor_role`, `action`, `result`, `details`).
2. **Потік передачі телеметрії (`Sequence Diagram №1`):**
   - Уточнено автентифікацію стенда за заголовком `X-Station-Key` (`Organization.api_key`, `kind=test_station`) з відповіддю `401` при помилці.
   - Уточнено контракт `POST /api/v1/telemetry/`, відповіді `201 {"session_id", "status": "analyzed", "critical_points"}` та `422 {"status": "rejected", "errors"}`.
   - Додано обов'язкове збереження `TestSession(status="rejected")` та виклик `core.audit.log_event(...)` з `actor=None`, `actor_label=station.name`.
3. **Матриця Захмана (рядки 3–5):**
   - Прив'язано до реальних артефактів репозиторію: `core/models.py`, `telemetry/catalog.py`, `telemetry/quality.py`, `telemetry/detection.py`, `POST /api/v1/telemetry/`, `manage.py simulate_test`, PostgreSQL (Supabase Session pooler) / SQLite.

---

## 2. Class Diagram (`core/models.py`, PlantUML)

```plantuml
@startuml CriticalPoint_Class_Diagram
skinparam classAttributeIconSize 0
hide empty methods

class User <<Django Auth>> {
  +id: int
  +username: str
}

class Organization {
  +id: int
  +name: str
  +kind: Kind {test_station, service, insurer, regulator}
  +api_key: str [unique, null]
}

class Profile {
  +role: Role {owner, station_operator, service_mechanic, insurer, inspector, dg_admin}
}

class Vehicle {
  +vin: str(64) [unique]
  +make: str
  +model: str
  +year: int
  +anonymized: bool
}

class TestSession {
  +started_at: datetime
  +received_at: datetime
  +status: Status {rejected, analyzed}
  +quality_errors: json
  +dtc_codes: json
  +classification: str = "confidential"
}

class TelemetryReading {
  +parameter: str
  +position: str
  +value: float
  +unit: str
  +recorded_at: datetime
}

class CriticalPoint {
  +component: str
  +parameter: str
  +position: str
  +value: float [null]
  +threshold: str
  +severity: Severity {warning, critical}
  +description: text
}

class Consent {
  +scope: Scope {report_summary, full_history}
  +purpose: str
  +granted_at: datetime
  +expires_at: datetime
  +revoked_at: datetime [null]
  +is_active(): bool
}

class DataRequest {
  +vin_requested: str(17)
  +scope: Consent.Scope
  +purpose: str
  +status: Status {approved, denied}
  +denial_reason: str
  +created_at: datetime
}

class AuditEvent {
  +timestamp: datetime
  +actor_label: str
  +actor_role: str
  +action: Action
  +object_type: str
  +object_id: str
  +result: Result {success, denied, error}
  +details: json
}

User "1" -- "0..1" Profile
Organization "0..1" -- "0..*" Profile
User "0..1" -- "0..*" Vehicle : owner
Vehicle "1" -- "0..*" TestSession : tests
Organization "1" -- "0..*" TestSession : station
User "0..1" -- "0..*" TestSession : operator
TestSession "1" *-- "0..*" TelemetryReading : readings
TestSession "1" *-- "0..*" CriticalPoint : critical_points
Vehicle "1" -- "0..*" Consent : consents
Organization "1" -- "0..*" Consent : grantee
User "1" -- "0..*" DataRequest : requester
Organization "0..1" -- "0..*" DataRequest
Vehicle "0..1" -- "0..*" DataRequest
User "0..1" -- "0..*" AuditEvent : actor

@enduml
```

---

## 3. Sequence Diagram №1: Передача телеметрії (`UC-02`, PlantUML)

```plantuml
@startuml CriticalPoint_Sequence_Telemetry
autonumber
actor "Тестовий стенд /\nСимулятор OBD-II" as Stand
participant "telemetry/views.py\nPOST /api/v1/telemetry/" as API
participant "Organization\n(DB)" as OrgDB
participant "telemetry/quality.py\n(Q1-Q6)" as Quality
participant "telemetry/detection.py\n(Catalog & DTC)" as Detect
database "PostgreSQL / SQLite\n(Vehicle, TestSession,\nReading, CriticalPoint)" as DB
participant "core/audit.py\nlog_event()" as Audit

Stand -> API : POST /api/v1/telemetry/\nHeader: X-Station-Key\nBody: JSON (vin, started_at, readings, dtc_codes)

API -> OrgDB : Перевірка api_key та kind="test_station"
alt Ключ відсутній або невірний
  OrgDB --> API : None
  API --> Stand : 401 Unauthorized\n{"status": "error", "error": "..."}
else Станцію авторизовано
  OrgDB --> API : Organization (station)
  API -> Quality : validate_telemetry_payload(payload)
  Quality --> API : errors (list[str])

  alt Є помилки якості (errors != [])
    API -> DB : transaction.atomic():\nget_or_create(Vehicle)\nTestSession(status="rejected", quality_errors=errors)
    API -> Audit : log_event(QUALITY_REJECT, DENIED,\nactor=None, actor_label=station.name)
    API --> Stand : 422 Unprocessable Entity\n{"status": "rejected", "errors": [...]}
  else Дані валідні (errors == [])
    API -> Detect : detect_critical_points(readings, dtc_codes)
    Detect --> API : findings (list[dict])
    API -> DB : transaction.atomic():\nget_or_create(Vehicle, owner=None)\nTestSession(status="analyzed")\nbulk_create(TelemetryReading)\nbulk_create(CriticalPoint)
    API -> Audit : log_event(TELEMETRY_UPLOAD, SUCCESS,\nactor=None, actor_label=station.name)
    API --> Stand : 201 Created\n{"session_id": id, "status": "analyzed", "critical_points": N}
  end
end
@enduml
```

---

## 4. Матриця Захмана 6×6 (фокус на рядках 3–5 для Data Governance та модуля прийому)

| Рівень (Perspective) | What (дані) | How (процеси) | Where (інфраструктура) | Who (ролі) | When (час) | Why (мотивація) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **1. Scope** *(узгоджено з Максимом)* | Діагностичні дані авто, критичні точки, згоди, аудит | Прийом телеметрії, контроль якості, керований обмін | Хмарна платформа, тестові станції, СТО, страхові | Власник, станція, СТО, страховик, інспектор, DG-адмін | Під час техогляду та при запиті даних | Підвищення безпеки руху та прозорий обмін даними |
| **2. Business Model** *(узгоджено з Максимом)* | 4 класи даних (внутрішні, персональні, конфіденційні, публічні) | Процеси UC-01…UC-07, політика доступу та згод | Взаємодія B2B/B2C через веб-портал та API стендів | Ролі з Паспорта проєкту та організації | Події тесту, надання/відкликання згоди | Виконання ЗУ «Про захист персональних даних» та GDPR |
| **3. System Model** | Сутності `core/models.py`: `Vehicle`, `TestSession`, `TelemetryReading`, `CriticalPoint`, `Consent`, `AuditEvent` | Чисті функції `validate_telemetry_payload()` (Q1–Q6) та `detect_critical_points()` | REST-контракт `POST /api/v1/telemetry/`, веб-маршрут `/station/` | Ролі RBAC (`core/permissions.py`), зовнішній стенд за `X-Station-Key` | Транзакційне збереження в момент прийому; перевірка `recorded_at >= test_started_at` | Гарантія цілісності й достовірності даних перед аналізом |
| **4. Technology Model** | Схема БД PostgreSQL (Supabase) / SQLite; JSON Schema (`Draft202012Validator`); каталог `PARAMETER_CATALOG` | Django 5.1 views (`ingest_telemetry`, `station_dashboard`), `transaction.atomic()`, `core.audit.log_event` | HTTPS/TLS до Supabase Session Pooler; HTTP JSON API з заголовком `X-Station-Key` | Django `User`/`Profile`, `Organization(kind=test_station)` | Перевірка ISO 8601 часових міток; `apply_retention` (365 дн. / 3 роки) | Відтворюваність, масштабованість та безпека збереження |
| **5. Detailed Repr.** | Таблиці `core_vehicle`, `core_testsession`, `core_telemetryreading`, `core_criticalpoint`, `core_auditevent` | Файли: `telemetry/catalog.py`, `telemetry/quality.py`, `telemetry/detection.py`, `telemetry/views.py`, `telemetry/simulator.py` | URL-маршрути у `telemetry/urls.py`, команда `manage.py simulate_test` | Тестові облікові записи (`operator1`, ключ `station-demo-key-1`) | Логування `timestamp` у `Europe/Kyiv` (`USE_TZ=True`) | Можливість незалежного модульного тестування (`telemetry/tests.py`) |
| **6. Functioning Ent.** | Реальні пакети телеметрії OBD-II, виявлені критичні точки, журнал аудиту | Щоденне тестування авто на станціях, відхилення неякісних пакетів, запити СТО/страхових/інспектора | Працюючий веб-портал Django + БД Supabase (PostgreSQL) | Оператори станцій, власники авто, механіки СТО, страховики, інспектори, DG-адмін | Графік роботи тестових станцій та автоматичний запуск політик зберігання | Безперервний контроль технічного стану авто та довіра до обміну даними |
