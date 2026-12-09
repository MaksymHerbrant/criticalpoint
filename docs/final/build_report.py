"""Збирає єдиний звіт з розділів учасників за структурою розділу 7 методичних вказівок.

    python docs/final/build_report.py        # → docs/final/report.md (+ docx/pdf через build.sh)
"""
import re
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1]
OUT = DOCS / "final" / "report.md"

FRONTMATTER = re.compile(r"\A---\n.*?\n---\n", re.S)
HEAD_NUM = re.compile(r"^(#+)\s+(?:(?:[ВДА]\d?\.)?\d+(?:\.\d+)*\.)\s+", re.M)
IMAGE = re.compile(r"!\[(?:Рис\.\s*\d+\.\s*)?([^\]]*)\]\(([^)\s]+)\)")


def read(rel):
    text = (DOCS / rel).read_text(encoding="utf-8")
    text = FRONTMATTER.sub("", text)
    base = (DOCS / rel).parent

    def fix_image(m):
        caption, path = m.group(1), m.group(2)
        return f"![{caption}]({(base / path).resolve()})"

    text = IMAGE.sub(fix_image, text)
    # Pandoc-markdown потребує порожнього рядка перед списком, CommonMark — ні; вирівнюємо.
    text = re.sub(r"(?m)^(?![ \t]*(?:[-*+]|\d+\.)[ \t])([^\n|#>][^\n]*)\n(?=[ \t]*(?:[-*+]|\d+\.)[ \t])", r"\1\n\n", text)
    text = text.replace("Посилання на макети Figma: *додати після завершення макетів (KAN-33…37).*",
                        "Окремі макети у Figma команда не створювала: інтерфейс реалізовано одразу в коді на основі UI-кіта, а опис і карту переходів усіх 13 екранів наведено в `docs/ostap/05_figma_screens.md`.")
    return HEAD_NUM.sub(r"\1 ", text).strip() + "\n"


def shift(text, by):
    """Зсунути рівні заголовків (за межами блоків коду)."""
    out, in_code = [], False
    for line in text.splitlines():
        if line.startswith("```"):
            in_code = not in_code
        if not in_code and re.match(r"^#{1,6} ", line):
            hashes, rest = line.split(" ", 1)
            line = "#" * max(1, min(6, len(hashes) + by)) + " " + rest
        out.append(line)
    return "\n".join(out) + "\n"


def drop_first_heading(text):
    return re.sub(r"\A\s*#{1,6} [^\n]*\n", "", text, count=1)


def sections(text, level):
    """Розбити текст на розділи заданого рівня: {заголовок: текст з заголовком}."""
    parts = re.split(rf"(?m)^(?={'#' * level} )", text)
    result = {}
    for part in parts:
        m = re.match(rf"{'#' * level} (.+)", part)
        if m:
            result[m.group(1).strip()] = part
    return result


def pick(secs, prefix):
    for title, body in secs.items():
        if title.startswith(prefix):
            return body
    raise KeyError(prefix)


def strip_code_blocks(text):
    return re.sub(r"```(?:plantuml|puml)?\n@startuml.*?@enduml\n```\n?", "", text, flags=re.S)


def number_figures(text):
    counter = 0

    def repl(m):
        nonlocal counter
        counter += 1
        return f"![Рис. {counter}. {m.group(1)}]({m.group(2)})"

    return re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", repl, text)


def img(rel, caption, width="16cm"):
    return f"![{caption}]({(DOCS / rel).resolve()}){{width={width}}}\n"


# --- джерела --------------------------------------------------------------
maksym = read("maksym/01_report_sections.md")
m1 = sections(maksym, 1)
m_intro = m1["Вступ"]
m_org = m1["Організація командної роботи"]
m_fr = sections(m1["Функціональні вимоги"], 2)
m_strat = m1["Стратегічний аналіз"]
m_appx = pick(m1, "Додаток 1")
m_sources = m1["Джерела"]

st_dg = read("stanislav/01_data_governance_requirements.md")
st_uc02 = read("stanislav/02_uc02_specification.md")
st_diag = sections(read("stanislav/03_diagrams_and_zachman.md"), 2)
st_tel = read("stanislav/04_telemetry_module_description.md")

os_uc = sections(read("ostap/02_uc03_uc05_specifications.md"), 1)
os_proto = sections(read("ostap/03_prototype_description.md"), 1)
os_test = sections(read("ostap/04_test_results.md"), 1)
os_cases = sections(read("ostap/01_test_cases.md"), 1)

my_nfr = read("mykola/01_nonfunctional_requirements.md")
my_uc = sections(read("mykola/02_uc04_uc06_uc07_specifications.md"), 1)
my_arch = sections(read("mykola/03_architecture.md"), 1)

integ = sections(read("integration/01_integration.md"), 1)

parts = [(DOCS / "final/parts/00_title.md").read_text(encoding="utf-8"), "\n```{=openxml}\nTOC_PLACEHOLDER\n```\n"]

# Вступ
parts.append("# Вступ {.unnumbered}\n\n" + shift(drop_first_heading(m_intro), 0))

# 1. Організація командної роботи
parts.append(m_org + "\n" + (DOCS / "final/parts/10_org_extra.md").read_text(encoding="utf-8"))

# 2. Вимоги до системи
req = ["# Вимоги до системи\n", "## Функціональні вимоги\n"]
req.append("Вимоги оформлено за шаблоном лабораторної роботи № 1: стабільні ідентифікатори, джерело, обґрунтування, пріоритет MoSCoW і спосіб перевірки. Колонка «Source» посилається на потреби зацікавлених сторін (SN) і бізнес-цілі (BG) з Додатка А.\n")
req.append(shift(pick(m_fr, "Use Case Diagram"), 1))
req.append(shift(pick(m_fr, "Функціональні вимоги"), 1) if any(t.startswith("Функціональні вимоги") for t in m_fr) else "")
req.append(shift(pick(m_fr, "Пріоритизація"), 1))
req.append("### Специфікації прецедентів\n")
req.append(shift(pick(m_fr, "Специфікація UC-01"), 2))
req.append("#### Специфікація UC-02\n\n" + drop_first_heading(st_uc02))
req.append(shift(os_uc["Специфікація UC-03"], 3))
req.append(shift(my_uc["Специфікація UC-04"], 3))
req.append(shift(os_uc["Специфікація UC-05"], 3))
req.append(shift(my_uc["Специфікація UC-06"], 3))
req.append(shift(my_uc["Специфікація UC-07"], 3))
req.append("## Нефункціональні вимоги\n\n" + shift(drop_first_heading(my_nfr), 1))
req.append("## Вимоги до управління даними\n\n" + shift(drop_first_heading(st_dg), 1))
parts.append("\n".join(req))

# 3. SWOT-аналіз
parts.append("# SWOT-аналіз\n\nSWOT-аналіз спирається на PEST- і PRESTCOM-аналіз зовнішнього середовища (методичні вказівки, п. 3).\n\n" + shift(drop_first_heading(m_strat), 0))

# 4. Архітектура системи
arch = ["# Архітектура системи\n"]
arch.append("## Use Case Diagram\n\nДіаграму прецедентів наведено в підрозділі «Функціональні вимоги» (рис. 1). Вона охоплює сім прецедентів UC-01…UC-07, шість ролей користувачів і зовнішню систему — тестовий стенд.\n")
arch.append("## Class Diagram\n\n" + img("stanislav/diagrams/class_diagram.png", "Class Diagram: сутності обміну даними (core/models.py)", "16.5cm")
            + "\nДіаграма класів відповідає моделям `core/models.py` з паспорта проєкту. Механізми governance мають власні класи: `Consent` (згода власника з обсягом і строком), `DataRequest` (запит споживача з рішенням) і `AuditEvent` (журнал). Звірку діаграми з паспортом наведено нижче.\n\n"
            + shift(strip_code_blocks(pick(st_diag, "Звірка")), 1))
arch.append("## Activity Diagram\n\n" + shift(pick(m_fr, "Activity Diagram UC-02"), 1) + shift(pick(m_fr, "Activity Diagram UC-04"), 1))
arch.append("## Sequence Diagram\n\n### Передача телеметрії зі стенда з перевіркою якості (UC-02)\n\n"
            + img("stanislav/diagrams/seq_uc02.png", "Sequence Diagram: передача телеметрії з перевіркою якості", "16.5cm")
            + "\nСтенд надсилає пакет з ключем станції; система перевіряє ключ, правила якості Q1–Q6, у разі успіху в одній транзакції зберігає тест, показники й критичні точки та записує подію аудиту.\n\n"
            + "### Запит СТО з перевіркою прав і згоди (UC-04)\n\n" + drop_first_heading(my_arch["Sequence Diagram: запит СТО з перевіркою прав і згоди"]))
arch.append("## Component і Deployment Diagram\n\n" + shift(my_arch["Component Diagram"], 2) + shift(my_arch["Deployment Diagram"], 2))
arch.append("## ER-модель\n\n" + drop_first_heading(my_arch["ER-модель"]))
arch.append("## Матриця Захмана\n\n" + drop_first_heading(pick(st_diag, "Матриця Захмана")))
parts.append("\n".join(arch))

# 5. Опис прототипу
proto = ["# Опис прототипу\n"]
proto.append("Репозиторій коду: https://github.com/MaksymHerbrant/criticalpoint (гілка `main`). Інструкція запуску — у `README.md`. Резервне відео демо-сценарію: посилання буде додано перед захистом.\n")
for key in ("Призначення", "Запуск", "Дизайн"):
    proto.append(shift(pick(os_proto, key), 1))
pages = pick(os_proto, "Сторінки прототипу")
pages = re.sub(r"(?ms)^## Сторінки споживачів і DG-адміністратора.*?(?=^## )", "", pages)
proto.append(shift(pages, 1))
proto.append(shift(integ["Сторінки споживачів і DG-адміністратора"], 2))
proto.append(shift(pick(os_proto, "Як інтерфейс"), 1))
proto.append("## Модуль прийому та аналізу даних\n\n" + shift(drop_first_heading(st_tel), 1))
parts.append("\n".join(proto))

# 6. Результати тестування
test = ["# Результати тестування\n"]
test.append(shift(pick(os_test, "Обсяг"), 1))
test.append(shift(integ["Оновлені результати тестування (після інтеграції)"], 1).replace("## Оновлені результати тестування (після інтеграції)", "## Зведені результати"))
for key in ("Доступність", "Безпека", "Швидкодія", "Обмеження"):
    test.append(shift(pick(os_test, key), 1))
parts.append("\n".join(test))

# 7. Висновки
parts.append((DOCS / "final/parts/90_conclusions.md").read_text(encoding="utf-8"))

# 8. Джерела
extra_sources = [
    "Regulation (EU) 2016/679 of the European Parliament and of the Council (General Data Protection Regulation).",
    "ISO/IEC 27001:2022. Information security, cybersecurity and privacy protection — Information security management systems — Requirements.",
    "ISO/IEC 25010:2023. Systems and software engineering — Systems and software Quality Requirements and Evaluation (SQuaRE) — Product quality model.",
    "DAMA International. DAMA-DMBOK: Data Management Body of Knowledge. 2nd ed. Technics Publications, 2017.",
    "Anderson D. J. Kanban: Successful Evolutionary Change for Your Technology Business. Blue Hole Press, 2010.",
    "Django 5.1 documentation. URL: https://docs.djangoproject.com/en/5.1/",
    "Supabase documentation: Connecting to Postgres. URL: https://supabase.com/docs/guides/database/connecting-to-postgres",
    "W3C. Web Content Accessibility Guidelines (WCAG) 2.1. URL: https://www.w3.org/TR/WCAG21/",
]
src = drop_first_heading(m_sources).rstrip("\n")
n = len(re.findall(r"(?m)^\d+\. ", src))
src += "\n" + "\n".join(f"{n + i + 1}. {s}" for i, s in enumerate(extra_sources)) + "\n"
parts.append("# Список використаних джерел {.unnumbered}\n\n" + src)

# Додатки
appx = ["# Додатки {.unnumbered}\n"]
appx.append("## Додаток А. Розширений аналіз вимог за шаблоном лабораторної роботи № 1 {.unnumbered}\n\n" + shift(drop_first_heading(m_appx), 1).replace("\n## ", "\n### ").replace("\n### ", "\n### "))
appx.append("## Додаток Б. Тест-кейси {.unnumbered}\n\nПовний протокол прогонів і шаблон звіту про дефект — у `docs/ostap/01_test_cases.md` репозиторію.\n\n"
            + shift(pick(os_cases, "Тест-кейси"), 1).replace("## Тест-кейси\n", "", 1)
            + shift(pick(os_cases, "Таблиця рішень"), 2)
            + shift(pick(os_cases, "Трасування"), 2))
parts.append("\n".join(appx))

text = number_figures("\n\n".join(parts))

# Посилання Остапа «(рис. N)» — на його власну нумерацію; зсуваємо на кількість рисунків перед розділом.
head, sep, tail = text.partition("\n# Опис прототипу\n")
offset = head.count("![Рис.")
proto_part, sep2, rest = tail.partition("\n# Результати тестування\n")
proto_part = re.sub(r"\(рис\. (\d+)\)", lambda m: f"(рис. {int(m.group(1)) + offset})", proto_part)
text = head + sep + proto_part + sep2 + rest

# Підрозділи ненумерованих розділів (Вступ, Джерела, Додатки) теж без номерів.
lines, inside = [], False
for line in text.splitlines():
    if line.startswith("# "):
        inside = "{.unnumbered}" in line
    elif inside and re.match(r"^#{2,6} ", line) and "{.unnumbered}" not in line:
        line += " {.unnumbered}"
    lines.append(line)
text = "\n".join(lines) + "\n"
OUT.write_text(text, encoding="utf-8")
print(f"{OUT} — {len(text.split())} слів, рисунків: {text.count('![Рис.')}")
