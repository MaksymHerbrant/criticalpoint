# CriticalPoint

Платформа автоматичного тестування автомобілів та розпізнавання критичних точок з архітектурою **Data Governance by Design**.

Тестова станція (постачальник даних) передає діагностичні показники автомобіля (OBD-II, гальма, шини, підвіска, електроніка, двигун) через REST API. Платформа перевіряє якість даних (правила `Q1–Q6`), виявляє критичні точки за порогами і кодами DTC, та за правилами рольового доступу (RBAC) й активної згоди власника передає результати споживачам: власнику, СТО, страховій компанії та контролюючому органу. Усі рішення фіксуються в журналі аудиту, а життєвий цикл даних контролюється політикою зберігання.

---

## Стек технологій

- **Python** 3.12+
- **Django** 5.1 (шаблони HTML + CSS, стандартна автентифікація Django)
- **Chart.js** (локальний бандл для графіків звіту власника)
- **SQLite** (локальна розробка за замовчуванням) / **Supabase PostgreSQL** (спільна БД через `DATABASE_URL`)
- **jsonschema** (валідація пакетів телеметрії Q1–Q6)

---

## Структура проєкту

| Шлях | Призначення |
| :--- | :--- |
| `criticalpoint/` | Налаштування Django (`settings.py`), коренева маршрутизація (`urls.py`) |
| `core/` | Спільні моделі даних (`core/models.py`), аудит (`core/audit.py`), права (`core/permissions.py`), базовий шаблон (`base.html`) |
| `accounts/` | Вхід/вихід, стартове перенаправлення за роллю, сигнали аудиту входу, команда `seed_demo` |
| `telemetry/` | API `POST /api/v1/telemetry/`, каталог параметрів, перевірка якості Q1–Q6, детекція критичних точок, симулятор `simulate_test`, сторінка `/station/` |
| `garage/` | Кабінет власника авто: список авто, історія тестів, звіт із графіками, керування згодами, команда `qa_acceptance` |
| `exchange/` | Політика керованого обміну (`policy.py: can_access`), створення й історія запитів споживачів, перегляд даних за роллю (механік, страховик, інспектор із маскуванням VIN) |
| `governance/` | Журнал аудиту для `dg_admin` (фільтри, пагінація, експорт CSV) та команда застосування політики зберігання `apply_retention` |
| `static/` | Спільні стилі `static/css/main.css`, шрифти Fira Sans, Chart.js |

---

## Швидкий старт (локально на SQLite)

Без змінної `DATABASE_URL` проєкт автоматично працює на локальній базі `db.sqlite3`.

### 1. Створити віртуальне середовище та встановити залежності

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**Linux / macOS:**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Застосувати міграції та заповнити демо-дані

```bash
python manage.py migrate
python manage.py seed_demo
```

### 3. Згенерувати тестові діагностичні дані (опційно)

```bash
python manage.py simulate_test --vin WVWZZZ1JZXW000001 --profile healthy
python manage.py simulate_test --vin WVWZZZ1JZXW000001 --profile worn
python manage.py simulate_test --vin WVWZZZ1JZXW000001 --profile broken
```

### 4. Запустити локальний сервер

```bash
python manage.py runserver
```

Відкрийте у браузері: http://127.0.0.1:8000/

---

## Підключення до спільної БД Supabase (PostgreSQL)

Supabase використовується **лише як PostgreSQL** (автентифікація залишається стандартною Django).

1. Увійдіть у проєкт **Supabase** → натисніть **Connect** (вгорі панелі проєкту).
2. Оберіть вкладку **Connection String** → **Session pooler** (порт `5432`, сумісний з IPv4 та постійними з'єднаннями Django).
3. Скопіюйте рядок підключення вигляду:
   ```text
   postgresql://postgres.<project-ref>:<password>@<host>.pooler.supabase.com:5432/postgres
   ```
4. Створіть файл `.env` у корені репозиторію на основі `.env.example` (**файл `.env` додано в `.gitignore`, ніколи не комітьте його в Git**):
   ```powershell
   Copy-Item .env.example .env
   ```
   (або `cp .env.example .env` на Linux/macOS)
5. Розкоментуйте та заповніть `DATABASE_URL` у `.env`:
   ```env
   DATABASE_URL=postgresql://postgres.<project-ref>:<password>@<host>.pooler.supabase.com:5432/postgres
   DJANGO_SECRET_KEY=<ваш-секретний-ключ>
   DJANGO_DEBUG=1
   ```
   SSL-з'єднання (`ssl_require=True`) вмикається автоматично для всіх PostgreSQL URL (`postgres://` / `postgresql://`).
6. Виконайте міграції та наповнення демо-даними на спільній БД:
   ```bash
   python manage.py migrate
   python manage.py seed_demo
   ```
7. Перевірте підключення командою:
   ```bash
   python manage.py check --database default
   ```

---

## Демо-користувачі

Команда `python manage.py seed_demo` створює (ідемпотентно) організації, 7 користувачів, 4 авто та згоди. Пароль для всіх облікових записів прототипу: **`demo12345`**.

| Логін | Роль | Організація | Стартова сторінка |
| :--- | :--- | :--- | :--- |
| `owner1` | `owner` (Власник авто) | — (Volkswagen Golf `WVWZZZ1JZXW000001`, Renault Megane `VF1RFB00X56123456`) | `/garage/` |
| `owner2` | `owner` (Власник авто) | — (Toyota Prius `JTDKB20U093123456`, BMW 320i `WBA3A5C51DF123456`) | `/garage/` |
| `operator1` | `station_operator` (Оператор станції) | Тестова станція «ТехТест Львів» (`X-Station-Key: station-demo-key-1`) | `/station/` |
| `mechanic1` | `service_mechanic` (Механік СТО) | СТО «АвтоМайстер» | `/exchange/requests/` |
| `insurer1` | `insurer` (Страховик) | Страхова компанія «Гарант» | `/exchange/requests/` |
| `inspector1` | `inspector` (Інспектор) | Державна інспекція техконтролю | `/exchange/requests/` |
| `dgadmin1` | `dg_admin` (DG-адміністратор) | — | `/governance/audit/` |

---

## Основні маршрути (URL)

| URL | Призначення | Доступ |
| :--- | :--- | :--- |
| `/accounts/login/`, `/accounts/logout/` | Вхід і вихід із системи | Усі |
| `/` | Перенаправлення на стартову сторінку ролі | Авторизовані |
| `/api/v1/telemetry/` | Прийом діагностичних пакетів OBD-II (`POST`, `X-Station-Key`) | Тестова станція |
| `/station/` | Тести станції та запуск симуляції | `station_operator` |
| `/garage/`, `/garage/<vin>/`, `/garage/report/<id>/` | Авто власника, історія тестів, звіт із графіками | `owner` |
| `/garage/<vin>/consents/` | Надання та відкликання згод | `owner` |
| `/exchange/request/` | Створення запиту даних за VIN | `service_mechanic`, `insurer`, `inspector` |
| `/exchange/requests/` | Історія власних запитів споживача | `service_mechanic`, `insurer`, `inspector` |
| `/exchange/view/<id>/` | Перегляд даних за обсягом і роллю (з повторною перевіркою згоди) | `service_mechanic`, `insurer`, `inspector` |
| `/governance/audit/` | Журнал аудиту з фільтрами, пагінацією та експортом CSV (`?export=csv`) | `dg_admin` |

---

## Корисні команди

### Політика зберігання даних (UC-07)

| Дані | Термін | Дія після завершення терміну |
| :--- | :--- | :--- |
| Сира телеметрія (`TelemetryReading`) | 365 днів | Видалення |
| Звіт і критичні точки (`Vehicle` / `TestSession`) | 3 роки (1095 днів) | Анонімізація (`VIN → SHA-256`, `owner = None`, `anonymized = True`) |
| Згоди (`Consent`, включно з відкликаними) | 3 роки після закінчення / відкликання | Видалення |
| Журнал аудиту (`AuditEvent`) | 3 роки | Видалення |

Пробний запуск (без змін у БД):
```bash
python manage.py apply_retention --dry-run
```

Реальне застосування політики зберігання (із записом `retention_run` у журнал аудиту):
```bash
python manage.py apply_retention
```

### Тести та приймальна перевірка QA

```bash
# Усі модульні та інтеграційні тести
python manage.py test

# Тести окремих модулів
python manage.py test exchange governance

# Приймальний прогін тест-кейсів (з автоматичним відкотом транзакції)
python manage.py qa_acceptance
```
