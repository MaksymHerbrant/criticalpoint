from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class ParameterSpec:
    """Опис параметра телеметрії з Паспорта проєкту CriticalPoint."""

    name: str
    component: str
    unit: str
    min_value: float
    max_value: float
    warning_label: str
    critical_label: str
    is_warning: Callable[[float], bool]
    is_critical: Callable[[float], bool]
    requires_position: bool = False


VALID_POSITIONS = ("FL", "FR", "RL", "RR")

PARAMETER_CATALOG: dict[str, ParameterSpec] = {
    "brake_pad_mm": ParameterSpec(
        name="brake_pad_mm",
        component="Гальмівна система",
        unit="mm",
        min_value=0.0,
        max_value=20.0,
        warning_label="< 4 mm",
        critical_label="< 3 mm",
        is_warning=lambda v: v < 4.0,
        is_critical=lambda v: v < 3.0,
        requires_position=True,
    ),
    "brake_efficiency_pct": ParameterSpec(
        name="brake_efficiency_pct",
        component="Гальмівна система",
        unit="%",
        min_value=0.0,
        max_value=100.0,
        warning_label="< 60 %",
        critical_label="< 50 %",
        is_warning=lambda v: v < 60.0,
        is_critical=lambda v: v < 50.0,
    ),
    "brake_fluid_moisture_pct": ParameterSpec(
        name="brake_fluid_moisture_pct",
        component="Гальмівна система",
        unit="%",
        min_value=0.0,
        max_value=10.0,
        warning_label="> 2 %",
        critical_label="> 3 %",
        is_warning=lambda v: v > 2.0,
        is_critical=lambda v: v > 3.0,
    ),
    "tire_tread_mm": ParameterSpec(
        name="tire_tread_mm",
        component="Шини",
        unit="mm",
        min_value=0.0,
        max_value=15.0,
        warning_label="< 3 mm",
        critical_label="< 1.6 mm",
        is_warning=lambda v: v < 3.0,
        is_critical=lambda v: v < 1.6,
        requires_position=True,
    ),
    "tire_pressure_kpa": ParameterSpec(
        name="tire_pressure_kpa",
        component="Шини",
        unit="kPa",
        min_value=0.0,
        max_value=600.0,
        warning_label="< 200 або > 280 kPa",
        critical_label="< 180 або > 320 kPa",
        is_warning=lambda v: v < 200.0 or v > 280.0,
        is_critical=lambda v: v < 180.0 or v > 320.0,
        requires_position=True,
    ),
    "shock_efficiency_pct": ParameterSpec(
        name="shock_efficiency_pct",
        component="Підвіска",
        unit="%",
        min_value=0.0,
        max_value=100.0,
        warning_label="< 60 %",
        critical_label="< 40 %",
        is_warning=lambda v: v < 60.0,
        is_critical=lambda v: v < 40.0,
    ),
    "battery_voltage_v": ParameterSpec(
        name="battery_voltage_v",
        component="Електроніка",
        unit="V",
        min_value=0.0,
        max_value=20.0,
        warning_label="< 12.2 V",
        critical_label="< 11.8 V",
        is_warning=lambda v: v < 12.2,
        is_critical=lambda v: v < 11.8,
    ),
    "coolant_temp_c": ParameterSpec(
        name="coolant_temp_c",
        component="Двигун",
        unit="°C",
        min_value=-40.0,
        max_value=150.0,
        warning_label="> 105 °C",
        critical_label="> 115 °C",
        is_warning=lambda v: v > 105.0,
        is_critical=lambda v: v > 115.0,
    ),
}

DTC_PREFIX_RULES: dict[str, tuple[str, str]] = {
    "P": ("warning", "Силовий агрегат (OBD-II)"),
    "U": ("warning", "Мережа / зв'язок (OBD-II)"),
    "C": ("critical", "Шасі / ABS"),
    "B": ("critical", "Кузов / подушки безпеки"),
}


# Українські назви для описів критичних точок (DEF-03); ті самі, що в garage/charts.py.
PARAMETER_LABELS_UK = {
    "brake_pad_mm": "Гальмівні колодки",
    "brake_efficiency_pct": "Ефективність гальм",
    "brake_fluid_moisture_pct": "Вологість гальмівної рідини",
    "tire_tread_mm": "Глибина протектора",
    "tire_pressure_kpa": "Тиск у шинах",
    "shock_efficiency_pct": "Ефективність амортизаторів",
    "battery_voltage_v": "Напруга акумулятора",
    "coolant_temp_c": "Температура охолоджувальної рідини",
}
POSITION_LABELS_UK = {"FL": "переднє ліве", "FR": "переднє праве", "RL": "заднє ліве", "RR": "заднє праве"}
