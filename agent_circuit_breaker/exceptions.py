"""Circuit breaker exceptions."""

from typing import Optional

from .types import CircuitState


class CircuitBreakerOpenError(Exception):
    """Raised when a call is attempted while the circuit is OPEN and no fallback is used."""

    def __init__(
        self,
        message: Optional[str] = None,
        state: Optional[CircuitState] = None,
    ) -> None:
        self.state = state or CircuitState.OPEN
        super().__init__(message or "Circuit breaker is open")
