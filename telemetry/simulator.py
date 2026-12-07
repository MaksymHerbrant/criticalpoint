from datetime import timedelta
from typing import Any

from django.utils import timezone

SIMULATION_PROFILES = ("healthy", "worn", "broken", "invalid")


def build_simulated_payload(
    vin: str = "WVWZZZ1JZXW000001",
    profile: str = "healthy",
    operator_username: str = "operator1",
) -> dict[str, Any]:
    """Генерує реалістичний пакет телеметрії OBD-II для заданого профілю."""
    if profile not in SIMULATION_PROFILES:
        raise ValueError(
            f"Невідомий профіль '{profile}'. Доступні: {', '.join(SIMULATION_PROFILES)}."
        )

    now = timezone.now()
    started = (now - timedelta(minutes=3)).replace(microsecond=0)
    recorded = (now - timedelta(minutes=1)).replace(microsecond=0)
    started_iso = started.isoformat()
    recorded_iso = recorded.isoformat()

    if profile == "invalid":
        return {
            "vin": "BAD_VIN_12345",
            "test_started_at": started_iso,
            "operator_username": operator_username,
            "readings": [
                {
                    "parameter": "brake_pad_mm",
                    "position": "CENTER",
                    "value": 25.0,
                    "unit": "cm",
                    "recorded_at": recorded_iso,
                }
            ],
            "dtc_codes": [],
        }

    if profile == "healthy":
        readings = [
            {"parameter": "brake_pad_mm", "position": "FL", "value": 8.5, "unit": "mm", "recorded_at": recorded_iso},
            {"parameter": "brake_pad_mm", "position": "FR", "value": 8.4, "unit": "mm", "recorded_at": recorded_iso},
            {"parameter": "brake_pad_mm", "position": "RL", "value": 9.0, "unit": "mm", "recorded_at": recorded_iso},
            {"parameter": "brake_pad_mm", "position": "RR", "value": 9.1, "unit": "mm", "recorded_at": recorded_iso},
            {"parameter": "brake_efficiency_pct", "position": "", "value": 82.0, "unit": "%", "recorded_at": recorded_iso},
            {"parameter": "brake_fluid_moisture_pct", "position": "", "value": 1.1, "unit": "%", "recorded_at": recorded_iso},
            {"parameter": "tire_tread_mm", "position": "FL", "value": 6.2, "unit": "mm", "recorded_at": recorded_iso},
            {"parameter": "tire_tread_mm", "position": "FR", "value": 6.1, "unit": "mm", "recorded_at": recorded_iso},
            {"parameter": "tire_tread_mm", "position": "RL", "value": 6.5, "unit": "mm", "recorded_at": recorded_iso},
            {"parameter": "tire_tread_mm", "position": "RR", "value": 6.4, "unit": "mm", "recorded_at": recorded_iso},
            {"parameter": "tire_pressure_kpa", "position": "FL", "value": 230.0, "unit": "kPa", "recorded_at": recorded_iso},
            {"parameter": "tire_pressure_kpa", "position": "FR", "value": 230.0, "unit": "kPa", "recorded_at": recorded_iso},
            {"parameter": "tire_pressure_kpa", "position": "RL", "value": 220.0, "unit": "kPa", "recorded_at": recorded_iso},
            {"parameter": "tire_pressure_kpa", "position": "RR", "value": 220.0, "unit": "kPa", "recorded_at": recorded_iso},
            {"parameter": "shock_efficiency_pct", "position": "", "value": 78.0, "unit": "%", "recorded_at": recorded_iso},
            {"parameter": "battery_voltage_v", "position": "", "value": 12.7, "unit": "V", "recorded_at": recorded_iso},
            {"parameter": "coolant_temp_c", "position": "", "value": 90.0, "unit": "°C", "recorded_at": recorded_iso},
        ]
        dtc_codes = []
    elif profile == "worn":
        readings = [
            {"parameter": "brake_pad_mm", "position": "FL", "value": 3.5, "unit": "mm", "recorded_at": recorded_iso},
            {"parameter": "brake_pad_mm", "position": "FR", "value": 3.8, "unit": "mm", "recorded_at": recorded_iso},
            {"parameter": "brake_efficiency_pct", "position": "", "value": 57.0, "unit": "%", "recorded_at": recorded_iso},
            {"parameter": "brake_fluid_moisture_pct", "position": "", "value": 2.4, "unit": "%", "recorded_at": recorded_iso},
            {"parameter": "tire_tread_mm", "position": "FL", "value": 2.5, "unit": "mm", "recorded_at": recorded_iso},
            {"parameter": "tire_pressure_kpa", "position": "FL", "value": 195.0, "unit": "kPa", "recorded_at": recorded_iso},
            {"parameter": "shock_efficiency_pct", "position": "", "value": 55.0, "unit": "%", "recorded_at": recorded_iso},
            {"parameter": "battery_voltage_v", "position": "", "value": 12.0, "unit": "V", "recorded_at": recorded_iso},
            {"parameter": "coolant_temp_c", "position": "", "value": 107.0, "unit": "°C", "recorded_at": recorded_iso},
        ]
        dtc_codes = ["P0420"]
    else:  # broken
        readings = [
            {"parameter": "brake_pad_mm", "position": "FL", "value": 2.1, "unit": "mm", "recorded_at": recorded_iso},
            {"parameter": "brake_efficiency_pct", "position": "", "value": 42.0, "unit": "%", "recorded_at": recorded_iso},
            {"parameter": "brake_fluid_moisture_pct", "position": "", "value": 3.8, "unit": "%", "recorded_at": recorded_iso},
            {"parameter": "tire_tread_mm", "position": "FR", "value": 1.2, "unit": "mm", "recorded_at": recorded_iso},
            {"parameter": "tire_pressure_kpa", "position": "RL", "value": 165.0, "unit": "kPa", "recorded_at": recorded_iso},
            {"parameter": "shock_efficiency_pct", "position": "", "value": 35.0, "unit": "%", "recorded_at": recorded_iso},
            {"parameter": "battery_voltage_v", "position": "", "value": 11.4, "unit": "V", "recorded_at": recorded_iso},
            {"parameter": "coolant_temp_c", "position": "", "value": 121.0, "unit": "°C", "recorded_at": recorded_iso},
        ]
        dtc_codes = ["C0035", "B0010"]

    return {
        "vin": vin,
        "test_started_at": started_iso,
        "operator_username": operator_username,
        "readings": readings,
        "dtc_codes": dtc_codes,
    }
