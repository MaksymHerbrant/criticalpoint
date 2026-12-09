"""Підготовка даних звіту тесту: таблиця показників і графік (KAN-35).

Логіка — чисті функції над списками показників і критичних точок, щоб їх легко
було тестувати без бази. Одиниці, діапазони і вузли беремо з каталогу telemetry,
числові пороги для ліній графіка — з паспорта проєкту (тест перевіряє, що вони
збігаються з правилами каталогу).
"""
from telemetry.catalog import PARAMETER_CATALOG, VALID_POSITIONS

PARAMETER_LABELS = {
    "brake_pad_mm": "Гальмівні колодки",
    "brake_efficiency_pct": "Ефективність гальм",
    "brake_fluid_moisture_pct": "Вологість гальмівної рідини",
    "tire_tread_mm": "Глибина протектора",
    "tire_pressure_kpa": "Тиск у шинах",
    "shock_efficiency_pct": "Ефективність амортизаторів",
    "battery_voltage_v": "Напруга акумулятора",
    "coolant_temp_c": "Температура охолоджувальної рідини",
}

POSITION_LABELS = {
    "FL": "переднє ліве",
    "FR": "переднє праве",
    "RL": "заднє ліве",
    "RR": "заднє праве",
}

# Числові пороги з паспорта: лінії на графіку.
THRESHOLD_LINES = {
    "brake_pad_mm": {"warning": [4.0], "critical": [3.0]},
    "brake_efficiency_pct": {"warning": [60.0], "critical": [50.0]},
    "brake_fluid_moisture_pct": {"warning": [2.0], "critical": [3.0]},
    "tire_tread_mm": {"warning": [3.0], "critical": [1.6]},
    "tire_pressure_kpa": {"warning": [200.0, 280.0], "critical": [180.0, 320.0]},
    "shock_efficiency_pct": {"warning": [60.0], "critical": [40.0]},
    "battery_voltage_v": {"warning": [12.2], "critical": [11.8]},
    "coolant_temp_c": {"warning": [105.0], "critical": [115.0]},
}

STATUS_LABELS = {
    "ok": "Норма",
    "warning": "Попередження",
    "critical": "Критично",
}

VERDICTS = {
    "ok": ("ok", "Справний", "Критичних точок не виявлено."),
    "warning": ("warning", "Потрібна увага", "Є попередження: варто запланувати обслуговування."),
    "critical": ("critical", "Критично", "Є критичні точки: авто потребує ремонту до наступної поїздки."),
    "rejected": ("", "Дані відхилено", "Станція передала неякісний пакет даних, тому звіт не сформовано."),
}

_POSITION_ORDER = {pos: i for i, pos in enumerate(VALID_POSITIONS)}
_PARAMETER_ORDER = {name: i for i, name in enumerate(PARAMETER_CATALOG)}


def parameter_label(parameter):
    return PARAMETER_LABELS.get(parameter, parameter)


def position_label(position):
    return POSITION_LABELS.get(position, "")


def session_verdict(status, severities):
    """Підсумок звіту: ключ із VERDICTS за статусом сесії і рівнями критичних точок."""
    if status == "rejected":
        return "rejected"
    if "critical" in severities:
        return "critical"
    if "warning" in severities:
        return "warning"
    return "ok"


def _severity_index(critical_points):
    """(parameter, position) -> найвищий рівень серед критичних точок сесії."""
    index = {}
    for cp in critical_points:
        key = (cp["parameter"], cp.get("position") or "")
        if index.get(key) != "critical":
            index[key] = cp["severity"]
    return index


def _y_range(spec, values, thresholds):
    """Межі осі Y: показники і пороги з відступом, але в межах допустимого діапазону."""
    points = list(values) + thresholds.get("warning", []) + thresholds.get("critical", [])
    low, high = min(points), max(points)
    pad = (high - low) * 0.2 or max(abs(high) * 0.1, 1.0)
    return (
        round(max(spec.min_value, low - pad), 2),
        round(min(spec.max_value, high + pad), 2),
    )


def build_report_data(readings, critical_points):
    """Групує показники за параметром для таблиці і графіка.

    readings: [{"parameter", "position", "value", "unit"}, ...]
    critical_points: [{"parameter", "position", "severity"}, ...]
    Повертає список груп у порядку каталогу; невідомі параметри пропускаються.
    """
    severity = _severity_index(critical_points)
    grouped = {}
    for reading in readings:
        name = reading["parameter"]
        if name in PARAMETER_CATALOG:
            grouped.setdefault(name, []).append(reading)

    groups = []
    for name in sorted(grouped, key=_PARAMETER_ORDER.get):
        spec = PARAMETER_CATALOG[name]
        rows = sorted(grouped[name], key=lambda r: _POSITION_ORDER.get(r.get("position") or "", -1))
        points = []
        for x, reading in enumerate(rows, start=1):
            position = reading.get("position") or ""
            status = severity.get((name, position), "ok")
            points.append({
                "x": x,
                "position": position,
                "position_label": position_label(position),
                "value": reading["value"],
                "status": status,
                "status_label": STATUS_LABELS[status],
            })
        thresholds = THRESHOLD_LINES.get(name, {"warning": [], "critical": []})
        y_min, y_max = _y_range(spec, [p["value"] for p in points], thresholds)
        groups.append({
            "parameter": name,
            "label": parameter_label(name),
            "component": spec.component,
            "unit": spec.unit,
            "warning_label": spec.warning_label,
            "critical_label": spec.critical_label,
            "thresholds": thresholds,
            "y_min": y_min,
            "y_max": y_max,
            "points": points,
        })
    return groups
