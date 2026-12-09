from typing import Any

from .catalog import DTC_PREFIX_RULES, PARAMETER_CATALOG, PARAMETER_LABELS_UK, POSITION_LABELS_UK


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
        label = PARAMETER_LABELS_UK.get(spec.name, spec.name)
        if position in POSITION_LABELS_UK:
            label = f"{label}, {POSITION_LABELS_UK[position]}"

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
                        f"{label}: {value} {spec.unit} — критично (поріг {spec.critical_label})."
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
                        f"{label}: {value} {spec.unit} — попередження (поріг {spec.warning_label})."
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
