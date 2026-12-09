---
title: "CriticalPoint — архітектура, діаграми та ER-модель"
subtitle: "Виконавець: Вагурак Микола (архітектор і backend, обмін даними). Версія v1.0 від 09.12.2026"
lang: uk
---

У цьому розділі наведено архітектурні моделі платформи **CriticalPoint**, узгоджені з Паспортом проєкту та реалізацією репозиторію (`core/models.py`, `exchange/`, `governance/`, `criticalpoint/settings.py`). Усі діаграми збережено у вихідному форматі PlantUML у каталозі `docs/mykola/diagrams/`.

---

## 1. Sequence Diagram №2: запит СТО з перевіркою прав і згоди (KAN-27)

**Вихідний файл:** `docs/mykola/diagrams/seq_exchange_request.puml`

![Sequence Diagram №2: запит СТО з перевіркою прав і згоди](diagrams/seq_exchange_request.png)

Діаграма описує двофазну взаємодію при виконанні прецеденту **UC-04** (на прикладі механіка СТО `service_mechanic`):

1. **Фаза 1 — Подання запиту (`POST /exchange/request/`):**
   - Декоратор `@role_required(Role.MECHANIC, Role.INSURER, Role.INSPECTOR)` перевіряє роль користувача (інші ролі отримують `HTTP 403` + запис `access_denied`).
   - Представлення знаходить `Vehicle` за введеним VIN і делегує ухвалення рішення чистій функції політики `exchange.policy.can_access(user, vehicle, scope)`.
   - Політика перевіряє існування авто, статус анонімізації (`anonymized=False`), допустимість обсягу для ролі та наявність активної згоди `Consent` (`revoked_at IS NULL AND expires_at > NOW()`) для організації споживача.
   - Незалежно від результату створюється запис `DataRequest` (`status="approved"` або `status="denied"` із `denial_reason`), а в журнал аудиту через `core.audit.log_event` записується подія `data_request` (`success`) або `access_denied` (`denied`) із замаскованим VIN (`mask_vin`).
2. **Фаза 2 — Відкриття даних із повторною перевіркою згоди (`GET /exchange/view/<id>/`):**
   - Перевіряється належність запиту поточному користувачу (`data_request.requester_id == request.user.id`; чужий запит → `HTTP 403` + `access_denied`).
   - Політика `can_access(...)` викликається **повторно** при кожному відкритті сторінки. Якщо власник устиг відкликати згоду (UC-05) або її строк минув, доступ негайно блокується (`HTTP 403`, сторінка `access_revoked.html` без даних авто, аудит `access_denied`).
   - За підтвердженого доступу система завантажує дані виключно в дозволеному обсязі (механік отримує історію й телеметрію без даних власника; страховик — лише підсумок останнього звіту; інспектор — лише критичні точки й замаскований VIN) і записує `report_view` (`success`).

---

## 2. Component Diagram: модульна архітектура системи (KAN-28)

**Вихідний файл:** `docs/mykola/diagrams/component_diagram.puml`

![Component Diagram: архітектура модулів CriticalPoint](diagrams/component_diagram.png)

Платформа реалізована як **модульний моноліт на Django 5.1 (Python 3.12)** із чітким вертикальним поділом на 6 застосунків, об'єднаних спільним контрактом `core/`:

| Компонент | Відповідальність | Зв'язки |
| :--- | :--- | :--- |
| **`core/`** | Єдине джерело правди: 9 ORM-моделей (`models.py`), точка запису аудиту (`audit.py: log_event`), RBAC-декоратор і маскування VIN (`permissions.py: role_required, mask_vin`), базовий шаблон `base.html`. | Використовується всіма прикладними застосунками; працює з БД через Django ORM. |
| **`criticalpoint/`** | Коренева конфігурація (`settings.py` із `dj-database-url` та `python-dotenv`), маршрутизація (`urls.py`), WSGI, CSRF та сесії. | Диспетчеризує HTTP-запити до 5 прикладних застосунків. |
| **`accounts/`** | Вхід/вихід (Django Auth, хешування паролів PBKDF2), стартове перенаправлення за роллю, сигнали аудиту `LOGIN`/`LOGIN_FAILED`, команда `seed_demo`. | Залежить лише від `core/`. |
| **`telemetry/`** | REST API `POST /api/v1/telemetry/` (`X-Station-Key`), каталог параметрів, перевірка якості Q1–Q6 (`jsonschema`), детекція критичних точок і DTC, симулятор `simulate_test`, сторінка `/station/`. | Залежить лише від `core/`. |
| **`garage/`** | Кабінет власника авто: список авто, історія тестів, звіт із графіками Chart.js, надання/відкликання згод, приймальні тести `qa_acceptance`. | Залежить від `core/` та каталогу `telemetry/catalog.py`. |
| **`exchange/`** | Політика доступу `can_access()`, створення та перегляд запитів споживачів (`/exchange/request/`, `/exchange/requests/`, `/exchange/view/<id>/`), мінімізація даних за роллю. | Залежить лише від `core/`. |
| **`governance/`** | Журнал аудиту для `dg_admin` (`/governance/audit/` із фільтрами, пагінацією та CSV-експортом) і команда політики зберігання `apply_retention`. | Залежить лише від `core/`. |

Така структура дозволяє чотирьом розробникам працювати незалежно у власних застосунках без конфліктів у коді та гарантує дотримання принципів **Data Governance by Design** наскрізно через `core/`.

---

## 3. Deployment Diagram: схема розгортання (KAN-28)

**Вихідний файл:** `docs/mykola/diagrams/deployment_diagram.puml`

![Deployment Diagram: схема розгортання CriticalPoint](diagrams/deployment_diagram.png)

Архітектура розгортання розділяє клієнтські вузли, сервер застосунку та керовану хмарну БД:

1. **Клієнтський вузол (Веб-браузер):** користувачі всіх 6 ролей взаємодіють із Django через HTTP/HTTPS, використовуючи стандартні сесійні cookies та CSRF-захист (без Supabase Auth).
2. **Тестова станція:** тестовий стенд (або CLI-симулятор `manage.py simulate_test`) передає JSON-пакети телеметрії на `POST /api/v1/telemetry/` з автентифікацією через HTTP-заголовок `X-Station-Key`.
3. **Сервер застосунку (Python 3.12 / Django 5.1):**
   - Обслуговує веб-інтерфейс, REST API та статичні файли (`static/css/main.css`, шрифти Fira Sans, локальний `chart.umd.min.js`).
   - Зчитує конфігурацію (`DATABASE_URL`, `DJANGO_SECRET_KEY`, `DJANGO_DEBUG`) із локального файлу `.env` через `python-dotenv` (файл `.env` виключено з Git).
   - Періодично (через системний планувальник або вручну `dg_admin`) виконує `python manage.py apply_retention` для очищення й анонімізації даних.
4. **Спільна БД — Supabase PostgreSQL (Session pooler, порт 5432):**
   - Підключення через `dj-database-url` та драйвер `psycopg[binary]` із постійними з'єднаннями (`conn_max_age=600`) і обов'язковим шифруванням **TLS (`ssl_require=True`)** для всіх `postgres://`/`postgresql://` URL.
5. **Локальний режим розробки (SQLite):** за відсутності `DATABASE_URL` система автоматично перемикається на `db.sqlite3` без SSL, що усуває залежність розробників від зовнішньої БД.

---

## 4. ER-модель бази даних (KAN-29)

**Вихідний файл:** `docs/mykola/diagrams/er_model.puml`

![ER-модель бази даних CriticalPoint із core/models.py](diagrams/er_model.png)

Модель даних побудовано безпосередньо з `core/models.py` (9 сутностей проєкту + стандартна таблиця `auth_user` Django):

| Таблиця / Модель | Ключові атрибути та обмеження | Політика видалення (`on_delete`) та зберігання |
| :--- | :--- | :--- |
| `auth_user` (`User`) | `id` (PK), `username` (UK), `password` (PBKDF2) | Базова сутність автентифікації Django |
| `core_organization` (`Organization`) | `id` (PK), `name`, `kind`, `api_key` (UK, NULL) | Захищена від видалення при наявності тестів (`PROTECT`) |
| `core_profile` (`Profile`) | `user_id` (FK, UK, 1:1), `role`, `organization_id` (FK, NULL) | `CASCADE` від `User`, `SET_NULL` від `Organization` |
| `core_vehicle` (`Vehicle`) | `vin` (UK, `VARCHAR(64)` — 17 симв. або SHA-256), `owner_id` (FK, NULL), `make`, `model`, `year`, `anonymized` | Через 3 роки після тесту: `vin → SHA-256`, `owner=None`, `anonymized=True` |
| `core_testsession` (`TestSession`) | `vehicle_id` (FK), `station_id` (FK), `operator_id` (FK, NULL), `started_at`, `received_at`, `status`, `quality_errors` (JSON), `dtc_codes` (JSON), `classification` | Зберігається 3 роки, потім авто анонімізується; сортування `-started_at` |
| `core_telemetryreading` (`TelemetryReading`) | `session_id` (FK), `parameter`, `position`, `value`, `unit`, `recorded_at` | Видаляється через **365 днів** (`apply_retention`) |
| `core_criticalpoint` (`CriticalPoint`) | `session_id` (FK), `component`, `parameter`, `position`, `value` (NULL для DTC), `threshold`, `severity`, `description` | Зберігається разом зі звітом `TestSession` |
| `core_consent` (`Consent`) | `vehicle_id` (FK), `grantee_id` (FK), `scope`, `purpose`, `granted_at`, `expires_at`, `revoked_at` (NULL) | Видаляється через **3 роки** після закінчення/відкликання |
| `core_datarequest` (`DataRequest`) | `requester_id` (FK), `organization_id` (FK, NULL), `vin_requested` (17), `vehicle_id` (FK, NULL), `scope`, `purpose`, `status`, `denial_reason`, `created_at` | Фіксує кожен запит споживача та причину відмови |
| `core_auditevent` (`AuditEvent`) | `timestamp` (IDX), `actor_id` (FK, NULL), `actor_label`, `actor_role`, `action`, `object_type`, `object_id`, `result`, `details` (JSON) | Append-only; видаляється через **3 роки** (`apply_retention`) |

Особливість схеми для **Data Governance by Design**: поле `Vehicle.vin` має довжину 64 символи (а не 17), щоб без зміни схеми БД замінити 17-символьний VIN на 64-символьний hex-дайджест SHA-256 під час анонімізації, а `TestSession.station` має `on_delete=PROTECT`, що запобігає випадковій втраті походження діагностичних даних.
