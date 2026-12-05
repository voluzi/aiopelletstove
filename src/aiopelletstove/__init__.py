"""Async pellet stove register client."""

from .client import PelletStove
from .exceptions import (
    PelletStoveAuthError,
    PelletStoveConnectionError,
    PelletStoveError,
    PelletStovePowerOutcomeUnknownError,
    PelletStoveReadOnlyError,
    PelletStoveRejectedError,
    PelletStoveResponseError,
    PelletStoveValueError,
)
from .models import (
    TOGGLE_BLOCKED_STATES,
    FanRegulation,
    PowerCommandOutcome,
    PowerResult,
    PowerState,
    StoveState,
)
from .registers import (
    CANALIZATION_REGISTERS,
    EXTRACTOR_REGISTERS,
    FACTORY_REGISTERS,
    RESELLER_REGISTERS,
    TECHNICAL_REGISTERS,
    TECHNICIAN_REGISTERS,
    Register,
)

__all__ = [
    "CANALIZATION_REGISTERS",
    "EXTRACTOR_REGISTERS",
    "FACTORY_REGISTERS",
    "RESELLER_REGISTERS",
    "TECHNICAL_REGISTERS",
    "TECHNICIAN_REGISTERS",
    "TOGGLE_BLOCKED_STATES",
    "FanRegulation",
    "PelletStove",
    "PelletStoveAuthError",
    "PelletStoveConnectionError",
    "PelletStoveError",
    "PelletStovePowerOutcomeUnknownError",
    "PelletStoveReadOnlyError",
    "PelletStoveRejectedError",
    "PelletStoveResponseError",
    "PelletStoveValueError",
    "PowerCommandOutcome",
    "PowerResult",
    "PowerState",
    "Register",
    "StoveState",
]
