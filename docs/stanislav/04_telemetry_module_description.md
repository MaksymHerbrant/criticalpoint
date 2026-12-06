# Опис модуля прийому та аналізу даних (`telemetry/`)

Модуль `telemetry/` відповідає за прийом діагностичних пакетів від тестових станцій, перевірку якості даних (Q1–Q6), виявлення критичних точок та надання інтерфейсу оператора станції.

## Структура модуля

- `telemetry/catalog.py` — єдиний каталог параметрів (`PARAMETER_CATALOG`) з Паспорта проєкту: містить 8 діагностичних параметрів, еталонні одиниці виміру, допустимі діапазони, лямбда-правила порогів `warning` і `critical`, вимогу позиції колеса/осі (`requires_position`), а також правила класифікації кодів DTC (`DTC_PREFIX_RULES`).
- `telemetry/quality.py` — чиста функція `validate_telemetry_payload(payload, *, now=None) -> list[str]`, яка поєднує JSON Schema (`jsonschema.Draft202012Validator`) та бізнес-правила **Q1–Q6**, повертаючи список зрозумілих повідомлень про помилки українською мовою.
- `telemetry/detection.py` — чиста функція `detect_critical_points(readings, dtc_codes) -> list[dict]`, що формує перелік критичних точок для збереження в `CriticalPoint` (пріоритет `critical` над `warning`, обробка кодів `P/U/C/B`).
- `telemetry/views.py`:
  - `ingest_telemetry` (`POST /api/v1/telemetry/`, `@csrf_exempt`): автентифікує станцію за заголовком `X-Station-Key` (`Organization.kind == "test_station"`), виконує валідацію якості, у межах `transaction.atomic()` створює або оновлює `Vehicle` (`owner=None` для нового VIN), зберігає `TestSession` (`analyzed` або `rejected`), `TelemetryReading`, `CriticalPoint` та реєструє подію через `core.audit.log_event`.
  - `station_dashboard` (`/station/`, `@role_required(Role.STATION_OPERATOR)`): відображає останні тести станції оператора та форму для запуску симуляції через внутрішній виклик API.
- `telemetry/simulator.py` і `telemetry/management/commands/simulate_test.py` — генератор тестових пакетів для профілів `healthy`, `worn`, `broken`, `invalid` і CLI-команда `python manage.py simulate_test --vin ... --profile ...`.
- `telemetry/templates/telemetry/station.html` — HTML-шаблон, що наслідує `base.html` і використовує стандартні CSS-класи Паспорта (`card`, `btn`, `btn-primary`, `table-data`, `badge-*`, `alert-*`, `form-row`).
- `telemetry/tests.py` — модульні та інтеграційні тести (`django.test.TestCase`), що перевіряють кожне правило Q1–Q6, авторизацію `401`, детекцію критичних точок, ізоляцію `/station/` та CLI-симулятор.
