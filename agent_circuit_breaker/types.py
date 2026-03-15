"""Type hints and enums for the circuit breaker."""

from enum import Enum


class CircuitState(str, Enum):
    """Circuit breaker state."""

    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"
