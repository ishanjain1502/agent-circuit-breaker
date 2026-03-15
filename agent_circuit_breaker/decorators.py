"""Sync and async decorators for the circuit breaker."""

import asyncio
import functools
from typing import Any, Callable, Optional, Tuple, TypeVar

from .breaker import CircuitBreaker
from .exceptions import CircuitBreakerOpenError
from .types import CircuitState

F = TypeVar("F", bound=Callable[..., Any])


def circuit_breaker(
    failure_threshold: int = 5,
    recovery_timeout: float = 60.0,
    failure_window: Optional[float] = None,
    failure_predicate: Optional[Callable[[BaseException], bool]] = None,
    fallback: Optional[Callable[..., Any]] = None,
    excluded_exceptions: Optional[Tuple[type, ...]] = None,
    *,
    on_state_change: Optional[Callable[[CircuitState, CircuitState], None]] = None,
    on_failure: Optional[Callable[[], None]] = None,
    on_success: Optional[Callable[[], None]] = None,
    on_open: Optional[Callable[[], None]] = None,
    on_close: Optional[Callable[[], None]] = None,
    on_half_open: Optional[Callable[[], None]] = None,
) -> Callable[[F], F]:
    """
    Decorator factory. Returns a decorator that wraps the function with a new
    CircuitBreaker. Detects async functions and returns an async wrapper.
    """
    breaker = CircuitBreaker(
        failure_threshold=failure_threshold,
        recovery_timeout=recovery_timeout,
        failure_window=failure_window,
        failure_predicate=failure_predicate,
        fallback=fallback,
        excluded_exceptions=excluded_exceptions,
        on_state_change=on_state_change,
        on_failure=on_failure,
        on_success=on_success,
        on_open=on_open,
        on_close=on_close,
        on_half_open=on_half_open,
    )

    def decorator(func: F) -> F:
        if asyncio.iscoroutinefunction(func):
            @functools.wraps(func)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                return await breaker.call_async(func, *args, **kwargs)
            return async_wrapper  # type: ignore[return-value]
        else:
            @functools.wraps(func)
            def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
                return breaker.call(func, *args, **kwargs)
            return sync_wrapper  # type: ignore[return-value]

    return decorator
