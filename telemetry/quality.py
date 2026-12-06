import re
from datetime import datetime
from typing import Any

from django.utils import timezone
from django.utils.dateparse import parse_datetime
from jsonschema import Draft202012Validator

from .catalog import PARAMETER_CATALOG, VALID_POSITIONS

VIN_REGEX = re.compile(r"^[A-HJ-NPR-Z0-9]{17}$")

TELEMETRY_JSON_SCHEMA = {
    "type": "object",
    "required": ["vin", "test_started_at", "operator_username", "readings"],
    "properties": {
        "vin": {"type": "string"},
        "test_started_at": {"type": "string"},
        "operator_username": {"type": "string", "minLength": 1},
        "readings": {
            "type": "array",
            "minItems": 1,
            "items": {
                "type": "object",
                "required": ["parameter", "value", "unit", "recorded_at"],
                "properties": {
                    "parameter": {"type": "string"},
                    "position": {"type": "string"},
                    "value": {"type": "number"},
                    "unit": {"type": "string"},
                    "recorded_at": {"type": "string"},
                },
            },
        },
        "dtc_codes": {
            "type": "array",
            "items": {"type": "string"},
        },
    },
}

_SCHEMA_VALIDATOR = Draft202012Validator(TELEMETRY_JSON_SCHEMA)


def _parse_iso_dt(raw: Any) -> datetime | None:
    if not isinstance(raw, str) or not raw.strip():
        return None
    dt = parse_datetime(raw)
    if dt is None:
        return None
    if timezone.is_naive(dt):
        dt = timezone.make_aware(dt, timezone.get_current_timezone())
    return dt


def validate_telemetry_payload(payload: Any, *, now: datetime | None = None) -> list[str]:
    """
    Перевіряє пакет телеметрії за правилами якості Q1–Q6 з Паспорта проєкту.
    Повертає список зрозумілих помилок українською (порожній список — пакет валідний).
    """
    if not isinstance(payload, dict):
        return ["Q2: Тіло запиту має бути JSON-об'єктом."]

    errors: list[str] = []
    current_time = now or timezone.now()

    # Q2: Базова JSON Schema перевірка обов'язкових полів та типів
    for err in _SCHEMA_VALIDATOR.iter_errors(payload):
        path = ".".join(str(p) for p in err.path)
        if err.validator == "required":
            errors.append(f"Q2: Відсутнє обов'язкове поле ({err.message}).")
        elif err.validator == "minItems":
            errors.append("Q2: Масив readings не може бути порожнім.")
        else:
            loc = f" у полі '{path}'" if path else ""
            errors.append(f"Q2: Некоректний формат даних{loc}: {err.message}.")

    # Q1: VIN — рівно 17 символів без I, O, Q
    vin = payload.get("vin")
    if not isinstance(vin, str) or not VIN_REGEX.match(vin):
        errors.append(
            "Q1: Некоректний VIN. Очікується рівно 17 символів ^[A-HJ-NPR-Z0-9]{17}$ (без літер I, O, Q)."
        )

    # Розбір test_started_at для Q5
    started_at = _parse_iso_dt(payload.get("test_started_at"))
    if "test_started_at" in payload and started_at is None:
        errors.append("Q5: Некоректний формат дати test_started_at (очікується ISO 8601).")

    readings = payload.get("readings")
    if not isinstance(readings, list):
        return errors

    for idx, reading in enumerate(readings, start=1):
        if not isinstance(reading, dict):
            continue

        param_name = reading.get("parameter")
        unit = reading.get("unit")
        value = reading.get("value")
        position = reading.get("position", "")
        recorded_raw = reading.get("recorded_at")

        # Q3: parameter є в каталозі, а unit збігається з каталогом
        spec = PARAMETER_CATALOG.get(param_name) if isinstance(param_name, str) else None
        if spec is None:
            errors.append(
                f"Q3: Показник #{idx}: невідомий параметр '{param_name}' (відсутній у каталозі)."
            )
        else:
            if unit != spec.unit:
                errors.append(
                    f"Q3: Показник #{idx} ({param_name}): одиниця виміру '{unit}' не збігається з каталогом ('{spec.unit}')."
                )

            # Q4: value у допустимому діапазоні (bool у Python є підкласом int, тому виключаємо його)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                if value < spec.min_value or value > spec.max_value:
                    errors.append(
                        f"Q4: Показник #{idx} ({param_name}): значення {value} поза допустимим діапазоном [{spec.min_value}; {spec.max_value}]."
                    )

            # Q6: position для шин і колодок — одне з FL, FR, RL, RR
            if spec.requires_position and position not in VALID_POSITIONS:
                errors.append(
                    f"Q6: Показник #{idx} ({param_name}): некоректна позиція '{position}'. Дозволено: {', '.join(VALID_POSITIONS)}."
                )

        # Q5: recorded_at не в майбутньому і не раніше test_started_at
        recorded_at = _parse_iso_dt(recorded_raw)
        if recorded_raw is not None and recorded_at is None:
            errors.append(
                f"Q5: Показник #{idx}: некоректний формат дати recorded_at (очікується ISO 8601)."
            )
        elif recorded_at is not None:
            if recorded_at > current_time:
                errors.append(
                    f"Q5: Показник #{idx}: час recorded_at ({recorded_raw}) не може бути в майбутньому."
                )
            if started_at is not None and recorded_at < started_at:
                errors.append(
                    f"Q5: Показник #{idx}: час recorded_at ({recorded_raw}) не може бути раніше test_started_at."
                )

    return errors
