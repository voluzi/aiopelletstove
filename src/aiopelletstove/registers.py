"""Register definitions and pure encoding helpers."""

import math
from dataclasses import dataclass
from typing import Literal

from .exceptions import (
    PelletStoveReadOnlyError,
    PelletStoveResponseError,
    PelletStoveValueError,
)
from .models import FanRegulation

Value = int | float | bool
Memory = Literal["ram", "eep"]


@dataclass(frozen=True)
class Register:
    name: str
    memory: Memory
    reg_id: int
    category: int = 2
    fmt: type[int] | type[float] | type[bool] = int
    read_only: bool = False
    minimum: int | float | None = None
    maximum: int | float | None = None
    scale: float = 1.0
    offset: int = 0
    high_byte_reg_id: int | None = None


AIR_TEMPERATURE = Register(
    "air_temperature", "ram", 1, fmt=float, read_only=True, scale=0.5
)
FLUE_TEMPERATURE = Register("flue_temperature", "ram", 2, read_only=True, offset=30)
POWER_STATE = Register("power_state", "ram", 33, read_only=True)
CURRENT_POWER = Register("current_power", "ram", 52, read_only=True)
FAN_SPEED = Register("fan_speed", "ram", 55, read_only=True, scale=10, offset=250)
TARGET_TEMPERATURE = Register("target_temperature", "eep", 125, minimum=7, maximum=40)
POWER_LEVEL = Register("power_level", "eep", 127, minimum=1, maximum=5)
LAST_ALARM = Register("last_alarm", "eep", 224, category=5, read_only=True)
TOTAL_HOURS = Register(
    "total_hours", "eep", 234, category=5, read_only=True, high_byte_reg_id=235
)
PARTIAL_HOURS = Register(
    "partial_hours", "eep", 236, category=5, read_only=True, high_byte_reg_id=237
)
IGNITION_COUNT = Register(
    "ignition_count", "eep", 238, category=5, read_only=True, high_byte_reg_id=239
)
STANDBY_MODE = Register("standby_mode", "eep", 77, category=11, fmt=bool)
BUZZER = Register("buzzer", "eep", 78, category=11, fmt=bool)
ENABLE_FAN = Register("enable_fan", "eep", 80, category=11, fmt=bool)
FAN_REGULATION = Register(
    "fan_regulation", "eep", 126, category=11, minimum=0, maximum=102
)

EXTRACTOR_INITIAL_CLEANING_SPEED = Register(
    "extractor_initial_cleaning_speed",
    "eep",
    0x8E,
    category=13,
    read_only=True,
    minimum=65,
    maximum=225,
    scale=5,
    offset=60,
)
EXTRACTOR_STARTUP_SPEED = Register(
    "extractor_startup_speed",
    "eep",
    0x88,
    category=13,
    read_only=True,
    minimum=65,
    maximum=225,
    scale=5,
    offset=60,
)
EXTRACTOR_IGNITION_SPEED = Register(
    "extractor_ignition_speed",
    "eep",
    0x87,
    category=13,
    read_only=True,
    minimum=65,
    maximum=225,
    scale=5,
    offset=60,
)
EXTRACTOR_PRELOAD_SPEED = Register(
    "extractor_preload_speed",
    "eep",
    0x91,
    category=13,
    read_only=True,
    minimum=65,
    maximum=225,
    scale=5,
    offset=60,
)
EXTRACTOR_PREHEATING_SPEED = Register(
    "extractor_preheating_speed",
    "eep",
    0x8F,
    category=13,
    read_only=True,
    minimum=65,
    maximum=225,
    scale=5,
    offset=60,
)
EXTRACTOR_POWER1_SPEED = Register(
    "extractor_power1_speed",
    "eep",
    0x89,
    category=13,
    read_only=True,
    minimum=65,
    maximum=225,
    scale=5,
    offset=60,
)
EXTRACTOR_POWER2_SPEED = Register(
    "extractor_power2_speed",
    "eep",
    0x8A,
    category=13,
    read_only=True,
    minimum=65,
    maximum=225,
    scale=5,
    offset=60,
)
EXTRACTOR_POWER3_SPEED = Register(
    "extractor_power3_speed",
    "eep",
    0x8B,
    category=13,
    read_only=True,
    minimum=65,
    maximum=225,
    scale=5,
    offset=60,
)
EXTRACTOR_POWER4_SPEED = Register(
    "extractor_power4_speed",
    "eep",
    0x8C,
    category=13,
    read_only=True,
    minimum=65,
    maximum=225,
    scale=5,
    offset=60,
)
EXTRACTOR_POWER5_SPEED = Register(
    "extractor_power5_speed",
    "eep",
    0x8D,
    category=13,
    read_only=True,
    minimum=65,
    maximum=225,
    scale=5,
    offset=60,
)
EXTRACTOR_WAITING_SPEED = Register(
    "extractor_waiting_speed",
    "eep",
    0x90,
    category=13,
    read_only=True,
    minimum=65,
    maximum=225,
    scale=5,
    offset=60,
)
EXTRACTOR_CLEANING_SPEED = Register(
    "extractor_cleaning_speed",
    "eep",
    0x92,
    category=13,
    read_only=True,
    minimum=65,
    maximum=225,
    scale=5,
    offset=60,
)

ENABLE_AIR_CHANNELING = Register(
    "enable_air_channeling", "eep", 0x37, category=6, minimum=0, maximum=2
)
SPEED_BLOW_2_1 = Register(
    "speed_blow_2_1",
    "eep",
    0x38,
    category=6,
    minimum=65,
    maximum=225,
    scale=5,
    offset=60,
)
SPEED_BLOW_2_2 = Register(
    "speed_blow_2_2",
    "eep",
    0x39,
    category=6,
    minimum=65,
    maximum=225,
    scale=5,
    offset=60,
)
SPEED_BLOW_2_3 = Register(
    "speed_blow_2_3",
    "eep",
    0x3A,
    category=6,
    minimum=65,
    maximum=225,
    scale=5,
    offset=60,
)
SPEED_BLOW_2_4 = Register(
    "speed_blow_2_4",
    "eep",
    0x3B,
    category=6,
    minimum=65,
    maximum=225,
    scale=5,
    offset=60,
)
SPEED_BLOW_2_5 = Register(
    "speed_blow_2_5",
    "eep",
    0x3C,
    category=6,
    minimum=65,
    maximum=225,
    scale=5,
    offset=60,
)
# On stoves with a mechanical cleaner, 0x3D/0x3E control cadence and duration.
SPEED_BLOW_3_1 = Register(
    "speed_blow_3_1",
    "eep",
    0x3D,
    category=6,
    minimum=65,
    maximum=225,
    scale=5,
    offset=60,
)
SPEED_BLOW_3_2 = Register(
    "speed_blow_3_2",
    "eep",
    0x3E,
    category=6,
    minimum=65,
    maximum=225,
    scale=5,
    offset=60,
)
SPEED_BLOW_3_3 = Register(
    "speed_blow_3_3",
    "eep",
    0x3F,
    category=6,
    minimum=65,
    maximum=225,
    scale=5,
    offset=60,
)
SPEED_BLOW_3_4 = Register(
    "speed_blow_3_4",
    "eep",
    0x40,
    category=6,
    minimum=65,
    maximum=225,
    scale=5,
    offset=60,
)
SPEED_BLOW_3_5 = Register(
    "speed_blow_3_5",
    "eep",
    0x41,
    category=6,
    minimum=65,
    maximum=225,
    scale=5,
    offset=60,
)

TIMEOUT_MINUTES = Register(
    "timeout_minutes", "eep", 0x00, category=8, read_only=True, minimum=5, maximum=25
)
IGNITION_MINUTES = Register(
    "ignition_minutes", "eep", 0x01, category=8, read_only=True, minimum=0, maximum=12
)
CADENCE_FIRE_POT_CLEANING = Register(
    "cadence_fire_pot_cleaning",
    "eep",
    0x02,
    category=8,
    read_only=True,
    minimum=3,
    maximum=240,
)
SCREW_ON = Register(
    "screw_on",
    "eep",
    0x03,
    category=8,
    read_only=True,
    fmt=float,
    minimum=0,
    maximum=8,
    scale=0.1,
)
SCREW_START = Register(
    "screw_start",
    "eep",
    0x04,
    category=8,
    read_only=True,
    fmt=float,
    minimum=0,
    maximum=8,
    scale=0.1,
)
SCREW_POWER1 = Register(
    "screw_power1",
    "eep",
    0x05,
    category=8,
    read_only=True,
    fmt=float,
    minimum=0.1,
    maximum=8,
    scale=0.1,
)
SCREW_POWER2 = Register(
    "screw_power2",
    "eep",
    0x06,
    category=8,
    read_only=True,
    fmt=float,
    minimum=0.1,
    maximum=8,
    scale=0.1,
)
SCREW_POWER3 = Register(
    "screw_power3",
    "eep",
    0x07,
    category=8,
    read_only=True,
    fmt=float,
    minimum=0.1,
    maximum=8,
    scale=0.1,
)
SCREW_POWER4 = Register(
    "screw_power4",
    "eep",
    0x08,
    category=8,
    read_only=True,
    fmt=float,
    minimum=0.1,
    maximum=8,
    scale=0.1,
)
SCREW_POWER5 = Register(
    "screw_power5",
    "eep",
    0x09,
    category=8,
    read_only=True,
    fmt=float,
    minimum=0.1,
    maximum=8,
    scale=0.1,
)
DELAY_ALARMS = Register(
    "delay_alarms", "eep", 0x0A, category=8, read_only=True, minimum=20, maximum=90
)
TIME_FIRE_POT_CLEANING = Register(
    "time_fire_pot_cleaning",
    "eep",
    0x0B,
    category=8,
    read_only=True,
    minimum=0,
    maximum=120,
)
MINIMUM_THRESHOL = Register(
    "minimum_threshol",
    "eep",
    0x0C,
    category=8,
    read_only=True,
    minimum=40,
    maximum=180,
    offset=30,
)
MAXIMUM_THRESHOL = Register(
    "maximum_threshol",
    "eep",
    0x0D,
    category=8,
    read_only=True,
    minimum=110,
    maximum=250,
    offset=30,
)
THRESHOL_BLOWER = Register(
    "threshol_blower",
    "eep",
    0x0E,
    category=8,
    read_only=True,
    minimum=50,
    maximum=210,
    offset=30,
)
EXHAUST_MOTOR_ON = Register(
    "exhaust_motor_on",
    "eep",
    0x0F,
    category=8,
    read_only=True,
    minimum=500,
    maximum=2800,
    scale=10,
    offset=250,
)
EXHAUST_MOTOR_START = Register(
    "exhaust_motor_start",
    "eep",
    0x10,
    category=8,
    read_only=True,
    minimum=500,
    maximum=2800,
    scale=10,
    offset=250,
)
EXHAUST_MOTOR_POWER_1 = Register(
    "exhaust_motor_power_1",
    "eep",
    0x11,
    category=8,
    read_only=True,
    minimum=500,
    maximum=2800,
    scale=10,
    offset=250,
)
EXHAUST_MOTOR_POWER_2 = Register(
    "exhaust_motor_power_2",
    "eep",
    0x12,
    category=8,
    read_only=True,
    minimum=500,
    maximum=2800,
    scale=10,
    offset=250,
)
EXHAUST_MOTOR_POWER_3 = Register(
    "exhaust_motor_power_3",
    "eep",
    0x13,
    category=8,
    read_only=True,
    minimum=500,
    maximum=2800,
    scale=10,
    offset=250,
)
EXHAUST_MOTOR_POWER_4 = Register(
    "exhaust_motor_power_4",
    "eep",
    0x14,
    category=8,
    read_only=True,
    minimum=500,
    maximum=2800,
    scale=10,
    offset=250,
)
EXHAUST_MOTOR_POWER_5 = Register(
    "exhaust_motor_power_5",
    "eep",
    0x15,
    category=8,
    read_only=True,
    minimum=500,
    maximum=2800,
    scale=10,
    offset=250,
)
SPEED_BLOWER_POWER_1 = Register(
    "speed_blower_power_1",
    "eep",
    0x16,
    category=8,
    read_only=True,
    minimum=65,
    maximum=225,
    scale=5,
    offset=60,
)
SPEED_BLOWER_POWER_2 = Register(
    "speed_blower_power_2",
    "eep",
    0x17,
    category=8,
    read_only=True,
    minimum=65,
    maximum=225,
    scale=5,
    offset=60,
)
SPEED_BLOWER_POWER_3 = Register(
    "speed_blower_power_3",
    "eep",
    0x18,
    category=8,
    read_only=True,
    minimum=65,
    maximum=225,
    scale=5,
    offset=60,
)
SPEED_BLOWER_POWER_4 = Register(
    "speed_blower_power_4",
    "eep",
    0x19,
    category=8,
    read_only=True,
    minimum=65,
    maximum=225,
    scale=5,
    offset=60,
)
SPEED_BLOWER_POWER_5 = Register(
    "speed_blower_power_5",
    "eep",
    0x1A,
    category=8,
    read_only=True,
    minimum=65,
    maximum=225,
    scale=5,
    offset=60,
)
THREHOL_OFF = Register(
    "threhol_off",
    "eep",
    0x1B,
    category=8,
    read_only=True,
    minimum=50,
    maximum=180,
    offset=30,
)
EXHAUST_SUCK_SPEED_IN_CLEANING = Register(
    "exhaust_suck_speed_in_cleaning",
    "eep",
    0x1C,
    category=8,
    read_only=True,
    minimum=500,
    maximum=2800,
    scale=10,
    offset=250,
)
SCREW_CLEANING = Register(
    "screw_cleaning",
    "eep",
    0x1D,
    category=8,
    read_only=True,
    fmt=float,
    minimum=0,
    maximum=8,
    scale=0.1,
)
ENCODER = Register(
    "encoder", "eep", 0x1E, category=8, read_only=True, fmt=bool, minimum=0, maximum=1
)
BREAKING_TIME = Register(
    "breaking_time",
    "eep",
    0x1F,
    category=8,
    read_only=True,
    fmt=float,
    minimum=0,
    maximum=0.5,
    scale=0.1,
)
INITIAL_CLEANING = Register(
    "initial_cleaning", "eep", 0x20, category=8, read_only=True, minimum=0, maximum=60
)
PRE_HEAT_TIME = Register(
    "pre_heat_time", "eep", 0x21, category=8, read_only=True, minimum=0, maximum=255
)
INITIAL_CLEANING_EXHAUST_SPEED = Register(
    "initial_cleaning_exhaust_speed",
    "eep",
    0x22,
    category=8,
    read_only=True,
    minimum=500,
    maximum=2800,
    scale=10,
    offset=250,
)
PRE_HEAT_EXHAUST_SPEED = Register(
    "pre_heat_exhaust_speed",
    "eep",
    0x23,
    category=8,
    read_only=True,
    minimum=500,
    maximum=2800,
    scale=10,
    offset=250,
)
WAITING_EXHSPEED = Register(
    "waiting_exhspeed",
    "eep",
    0x24,
    category=8,
    read_only=True,
    minimum=500,
    maximum=2800,
    scale=10,
    offset=250,
)

HALT_RESTART = Register("halt_restart", "eep", 0x25, category=7, minimum=0, maximum=10)
SUCK_MIN_OFF = Register("suck_min_off", "eep", 0x26, category=7, minimum=0, maximum=20)
PRELOAD_LIGHTS = Register(
    "preload_lights", "eep", 0x27, category=7, minimum=0, maximum=255
)
WAITING_FIRE = Register("waiting_fire", "eep", 0x28, category=7, minimum=0, maximum=255)
EXH_SPEED_PRELOAD = Register(
    "exh_speed_preload",
    "eep",
    0x29,
    category=7,
    minimum=250,
    maximum=2850,
    scale=10,
    offset=250,
)
DELTA_ON_OFF_AUTO = Register(
    "delta_on_off_auto",
    "eep",
    0x2A,
    category=7,
    fmt=float,
    minimum=0,
    maximum=15,
    scale=0.5,
)
DELAY_OFF_AUTO = Register(
    "delay_off_auto", "eep", 0x2B, category=7, minimum=2, maximum=120
)
OUTPUT_CHANGE = Register(
    "output_change", "eep", 0x2C, category=7, minimum=0, maximum=60
)
BLOWER_OFF = Register(
    "blower_off", "eep", 0x2D, category=7, minimum=65, maximum=225, scale=5, offset=60
)
KEYBOARD_LOCK = Register(
    "keyboard_lock", "eep", 0x2E, category=7, fmt=bool, minimum=0, maximum=1
)
BLACK_OUT = Register("black_out", "eep", 0x2F, category=7, minimum=0, maximum=60)
# Omit technician aliases 0x30-0x34 until mapped for each model variant.

PELLET_TYPE = Register(
    "pellet_type", "eep", 0x35, category=9, minimum=-9, maximum=9, offset=-9
)
CHIMNEY_TYPE = Register(
    "chimney_type", "eep", 0x36, category=9, minimum=-9, maximum=9, offset=-9
)

COMMON_REGISTERS = (
    AIR_TEMPERATURE,
    FLUE_TEMPERATURE,
    POWER_STATE,
    CURRENT_POWER,
    FAN_SPEED,
    TARGET_TEMPERATURE,
    POWER_LEVEL,
)
PREFERENCE_REGISTERS = (STANDBY_MODE, BUZZER, ENABLE_FAN, FAN_REGULATION)
DIAGNOSTIC_REGISTERS = (LAST_ALARM, TOTAL_HOURS, PARTIAL_HOURS, IGNITION_COUNT)
REGISTERS = COMMON_REGISTERS + PREFERENCE_REGISTERS + DIAGNOSTIC_REGISTERS

EXTRACTOR_REGISTERS = (
    EXTRACTOR_INITIAL_CLEANING_SPEED,
    EXTRACTOR_STARTUP_SPEED,
    EXTRACTOR_IGNITION_SPEED,
    EXTRACTOR_PRELOAD_SPEED,
    EXTRACTOR_PREHEATING_SPEED,
    EXTRACTOR_POWER1_SPEED,
    EXTRACTOR_POWER2_SPEED,
    EXTRACTOR_POWER3_SPEED,
    EXTRACTOR_POWER4_SPEED,
    EXTRACTOR_POWER5_SPEED,
    EXTRACTOR_WAITING_SPEED,
    EXTRACTOR_CLEANING_SPEED,
)
CANALIZATION_REGISTERS = (
    ENABLE_AIR_CHANNELING,
    SPEED_BLOW_2_1,
    SPEED_BLOW_2_2,
    SPEED_BLOW_2_3,
    SPEED_BLOW_2_4,
    SPEED_BLOW_2_5,
    SPEED_BLOW_3_1,
    SPEED_BLOW_3_2,
    SPEED_BLOW_3_3,
    SPEED_BLOW_3_4,
    SPEED_BLOW_3_5,
)
FACTORY_REGISTERS = (
    TIMEOUT_MINUTES,
    IGNITION_MINUTES,
    CADENCE_FIRE_POT_CLEANING,
    SCREW_ON,
    SCREW_START,
    SCREW_POWER1,
    SCREW_POWER2,
    SCREW_POWER3,
    SCREW_POWER4,
    SCREW_POWER5,
    DELAY_ALARMS,
    TIME_FIRE_POT_CLEANING,
    MINIMUM_THRESHOL,
    MAXIMUM_THRESHOL,
    THRESHOL_BLOWER,
    EXHAUST_MOTOR_ON,
    EXHAUST_MOTOR_START,
    EXHAUST_MOTOR_POWER_1,
    EXHAUST_MOTOR_POWER_2,
    EXHAUST_MOTOR_POWER_3,
    EXHAUST_MOTOR_POWER_4,
    EXHAUST_MOTOR_POWER_5,
    SPEED_BLOWER_POWER_1,
    SPEED_BLOWER_POWER_2,
    SPEED_BLOWER_POWER_3,
    SPEED_BLOWER_POWER_4,
    SPEED_BLOWER_POWER_5,
    THREHOL_OFF,
    EXHAUST_SUCK_SPEED_IN_CLEANING,
    SCREW_CLEANING,
    ENCODER,
    BREAKING_TIME,
    INITIAL_CLEANING,
    PRE_HEAT_TIME,
    INITIAL_CLEANING_EXHAUST_SPEED,
    PRE_HEAT_EXHAUST_SPEED,
    WAITING_EXHSPEED,
)
TECHNICIAN_REGISTERS = (
    HALT_RESTART,
    SUCK_MIN_OFF,
    PRELOAD_LIGHTS,
    WAITING_FIRE,
    EXH_SPEED_PRELOAD,
    DELTA_ON_OFF_AUTO,
    DELAY_OFF_AUTO,
    OUTPUT_CHANGE,
    BLOWER_OFF,
    KEYBOARD_LOCK,
    BLACK_OUT,
)
RESELLER_REGISTERS = (
    PELLET_TYPE,
    CHIMNEY_TYPE,
)
TECHNICAL_REGISTERS = (
    EXTRACTOR_REGISTERS
    + CANALIZATION_REGISTERS
    + FACTORY_REGISTERS
    + TECHNICIAN_REGISTERS
    + RESELLER_REGISTERS
)


def decode(reg: Register, raw: int) -> Value:
    if reg.fmt is bool:
        return bool(raw)
    value = raw * reg.scale + reg.offset
    return round(value, 1) if reg.fmt is float else int(value)


def encode(reg: Register, value: Value) -> int:
    if reg.read_only:
        raise PelletStoveReadOnlyError(f"{reg.name} is read-only")
    if not isinstance(value, (int, float)) or not math.isfinite(value):
        raise PelletStoveValueError(f"Invalid value for {reg.name}")
    if reg.minimum is not None and value < reg.minimum:
        raise PelletStoveValueError(f"{reg.name} minimum is {reg.minimum}")
    if reg.maximum is not None and value > reg.maximum:
        raise PelletStoveValueError(f"{reg.name} maximum is {reg.maximum}")
    if reg.fmt is bool and value not in (0, 1):
        raise PelletStoveValueError(f"{reg.name} requires a boolean")
    raw = (value - reg.offset) / reg.scale
    if reg.scale % 1:
        raw = round(raw, 9)
    if not raw.is_integer() or not 0 <= raw <= 255:
        raise PelletStoveValueError(f"Value cannot be encoded for {reg.name}")
    result = int(raw)
    if reg == FAN_REGULATION and None in unpack_fans(result):
        raise PelletStoveValueError("Invalid packed fan value")
    return result


def combine_bytes(low: int, high: int) -> int:
    if not (0 <= low <= 255 and 0 <= high <= 255):
        raise PelletStoveResponseError("Invalid counter byte")
    return (high << 8) | low


def unpack_fans(raw: int) -> tuple[FanRegulation | None, FanRegulation | None]:
    options = tuple(FanRegulation)
    low, high = raw % 16, raw // 16
    return (
        options[low] if 0 <= low < len(options) else None,
        options[high] if 0 <= high < len(options) else None,
    )


def pack_fans(fan2: FanRegulation, fan3: FanRegulation) -> int:
    options = tuple(FanRegulation)
    return options.index(fan2) + 16 * options.index(fan3)
