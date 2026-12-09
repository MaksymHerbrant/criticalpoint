# Частина Остапа Боднара: Frontend/UX і QA

Що де лежить у гілці `Frontend`, щоб зібрати загальний проєкт, звіт і презентацію.

## Код

| Шлях | Що це |
|---|---|
| `static/css/main.css` | стилі для всіх CSS-класів із паспорта; ними користуються сторінки всіх застосунків |
| `static/fonts/` | шрифти Fira Sans і Fira Sans Condensed з кирилицею (ліцензія SIL OFL, `OFL.txt`) |
| `static/js/base.js` | робить таблиці, ширші за екран, доступними з клавіатури (WCAG) |
| `static/js/vendor/chart.umd.min.js` | Chart.js 4.6.3 (ліцензія MIT) — локально, щоб демо працювало без інтернету |
| `core/templates/base.html` | дизайн базового шаблону: меню ролі, ім'я й роль, повідомлення. Блоки `title` і `content` не змінено, додано необов'язкові `extra_head` і `scripts` |
| `garage/` | сторінки власника (UC-03, UC-05): `/garage/`, `/garage/<vin>/`, `/garage/report/<id>/`, `/garage/<vin>/consents/`; спільна сторінка 403 |
| `garage/management/commands/qa_acceptance.py` | `python manage.py qa_acceptance` — повторний прогін тест-кейсів; усі зміни в БД відкочує |
| `garage/tests.py` | 26 тестів |

Змінено поза своїми папками (без цього застосунок не підключається):

- `criticalpoint/settings.py` — `"garage"` в `INSTALLED_APPS`, `STATICFILES_DIRS = [BASE_DIR / "static"]`;
- `criticalpoint/urls.py` — `path("garage/", include("garage.urls"))`.

Під час злиття з гілкою Вагурака М. у цих двох файлах треба залишити рядки обох гілок.

## Документи для звіту

| Файл | Розділ звіту |
|---|---|
| `02_uc03_uc05_specifications.md` | специфікації UC-03 і UC-05 (Додаток В) |
| `03_prototype_description.md` + `screenshots/` | «Опис прототипу» (11 рисунків) |
| `04_test_results.md` | «Результати тестування» |
| `01_test_cases.md` | тест-кейси, протокол прогону, дефекти — додаток до «Результатів тестування» |
| `05_figma_screens.md` | технічне завдання для макетів Figma і клікабельного прототипу (не для звіту) |
| `06_demo_video_script.md` | сценарій резервного демо-відео (не для звіту) |

Word-версія будь-якого розділу (рисунки підтягуються з `screenshots/`):

```bash
pandoc docs/ostap/03_prototype_description.md -o prototype.docx --resource-path=docs/ostap
```

## Презентація

`slides/ostap_slides.pptx` — 6 слайдів (16:9) для захисту: інтерфейс, звіт тесту, згоди, результати тестування, дефекти і план. Текст для виступу — у нотатках до слайдів. Слайди можна вставити в спільну презентацію: «Вставити → Повторно використати слайди» у PowerPoint або імпорт у Google Slides.

## Що лишилося після дня інтеграції

1. Дописати в `qa_acceptance` перевірки UC-04, UC-06, UC-07 і виконати 24 заблоковані кейси.
2. Пройти наскрізний сценарій E2E-01 на Supabase, перевірити інтерфейс у Firefox.
3. Дозняти скріншоти сторінок `exchange` і `governance` для «Опису прототипу».
4. Записати резервне відео за `06_demo_video_script.md`.
5. Вставити посилання на Figma в «Опис прототипу», розділ 3.4.
