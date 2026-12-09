# Частина Миколи Вагурака: архітектура, обмін даними, аудит і зберігання

Що де лежить у репозиторії, щоб зібрати загальний проєкт, фінальний звіт (KAN-52) і презентацію захисту (KAN-53).

## Код

| Шлях | Що це |
| :--- | :--- |
| `criticalpoint/settings.py` | підключено `exchange` і `governance` в `INSTALLED_APPS`; виправлено DEF-04 (`ssl_require` вмикається лише для PostgreSQL/Supabase URL) |
| `criticalpoint/urls.py` | підключено маршрути `/exchange/` і `/governance/` |
| `.env.example`, `README.md` | шаблон змінних оточення (Supabase Session pooler) та інструкція запуску локально і зі спільною БД (KAN-14) |
| `exchange/` | модуль керованого обміну даними (UC-04, KAN-44): `policy.py` (`can_access`), `forms.py`, `views.py`, `urls.py`, 6 шаблонів для механіка/страховика/інспектора, `tests.py` (19 тестів) |
| `governance/` | журнал аудиту `/governance/audit/` із фільтрами, пагінацією та експортом CSV (UC-06, KAN-45) і команда `apply_retention [--dry-run]` (UC-07, KAN-46), `tests.py` (6 тестів) |

Файли інших учасників (`core/`, `accounts/`, `telemetry/`, `garage/`, `static/`) **не змінювались**.

## Документи для звіту

| Файл | Розділ звіту |
| :--- | :--- |
| `01_uc04_uc06_uc07_specifications.md` | специфікації UC-04, UC-06 і UC-07 за Додатком В (KAN-58) |
| `02_diagrams_and_architecture.md` + `diagrams/` | Sequence Diagram №2 (KAN-27), Component і Deployment Diagram (KAN-28), ER-модель (KAN-29) — вихідники `.puml` та готові `.png` |
| `03_exchange_governance_module_description.md` | опис модулів `exchange/` і `governance/`, результати тестування, перелік виконаних задач для Додатка А, рефлексія Kanban для висновків |
| `04_defense_notes.md` | план виступу до слайдів і відповіді на питання захисту (не для звіту) |

Word-версія розділу з діаграмами (зображення автоматично підтягуються з `diagrams/`):

```bash
pandoc docs/mykola/02_diagrams_and_architecture.md -o architecture.docx --resource-path=docs/mykola
pandoc docs/mykola/01_uc04_uc06_uc07_specifications.md -o uc04_06_07.docx
pandoc docs/mykola/03_exchange_governance_module_description.md -o exchange_governance.docx
```

## Діаграми (`diagrams/`)

| Файл | Задача | Призначення |
| :--- | :--- | :--- |
| `seq_exchange_request.puml` / `.png` | KAN-27 | Sequence Diagram №2 «Запит СТО з перевіркою прав і згоди» |
| `component_diagram.puml` / `.png` | KAN-28 | Component Diagram (6 застосунків Django + `core/` + клієнти + БД) |
| `deployment_diagram.puml` / `.png` | KAN-28 | Deployment Diagram (браузер, стенд, Django, Supabase Session pooler TLS, SQLite, cron) |
| `er_model.puml` / `.png` | KAN-29 | ER-модель бази даних строго з `core/models.py` |

## Презентація

`slides/mykola_slides.pptx` (KAN-65) — 6 слайдів (16:9) у спільній палітрі CriticalPoint: архітектура, ER-модель, перевірка прав і згоди (кроки 2–4 демо), мінімізація даних за роллю (крок 6), журнал аудиту + політика зберігання + результати тестування (крок 7). Текст для виступу вшитий безпосередньо в нотатки кожного слайда (сумісно з `docs/ostap/slides/ostap_slides.pptx`).

## Перевірка після злиття

```bash
python manage.py test
python manage.py qa_acceptance
python manage.py apply_retention --dry-run
```
