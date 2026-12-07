from typing import Any

from .catalog import DTC_PREFIX_RULES, PARAMETER_CATALOG


def detect_critical_points(
    readings: list[dict[str, Any]],
    dtc_codes: list[str] | None = None,
) -> list[dict[str, Any]]:
    """
    Чиста функція виявлення критичних точок за порогами каталогу та кодами DTC.
    Повертає список словників, готових до створення об'єктів CriticalPoint.
    """
    findings: list[dict[str, Any]] = []

    for reading in readings:
        param_name = reading.get("parameter", "")
        spec = PARAMETER_CATALOG.get(param_name)
        if spec is None:
            continue

        value = float(reading["value"])
        position = reading.get("position", "") or ""
        pos_suffix = f" ({position})" if position else ""

        if spec.is_critical(value):
            findings.append(
                {
                    "component": spec.component,
                    "parameter": spec.name,
                    "position": position,
                    "value": value,
                    "threshold": spec.critical_label,
                    "severity": "critical",
                    "description": (
                        f"Критичне відхилення {spec.name}{pos_suffix}: "
                        f"значення {value} {spec.unit} (поріг: {spec.critical_label})."
                    ),
                }
            )
        elif spec.is_warning(value):
            findings.append(
                {
                    "component": spec.component,
                    "parameter": spec.name,
                    "position": position,
                    "value": value,
                    "threshold": spec.warning_label,
                    "severity": "warning",
                    "description": (
                        f"Попередження для {spec.name}{pos_suffix}: "
                        f"значення {value} {spec.unit} (поріг: {spec.warning_label})."
                    ),
                }
            )

    for raw_code in dtc_codes or []:
        code = str(raw_code).strip().upper()
        if not code:
            continue
        prefix = code[0]
        severity, component = DTC_PREFIX_RULES.get(
            prefix, ("warning", "Діагностика OBD-II")
        )
        findings.append(
            {
                "component": component,
                "parameter": code,
                "position": "",
                "value": None,
                "threshold": f"DTC {prefix}***",
                "severity": severity,
                "description": f"Зафіксовано код несправності OBD-II: {code} ({component}).",
            }
        )

    return findings
