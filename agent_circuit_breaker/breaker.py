"""Core CircuitBreaker class."""

import asyncio
import functools
import threading
from collections import deque
from typing import Any, Callable, Optional, Tuple, TypeVar

from .exceptions import CircuitBreakerOpenError

F = TypeVar("F", bound=Callable[..., Any])
from .types import CircuitState
from .utils import get_time


def _validate_config(
    failure_threshold: int,
    recovery_timeout: float,
    failure_window: Optional[float],
) -> None:
    if failure_threshold <= 0:
        raise ValueError("failure_threshold must be > 0")
    if recovery_timeout <= 0:
        raise ValueError("recovery_timeout must be > 0")
    if failure_window is not None and failure_window <= 0:
        raise ValueError("failure_window must be > 0 when provided")


class CircuitBreaker:
    """
    Circuit breaker for agent/LLM calls: monitors failures and opens after a threshold,
    then allows a single trial after recovery_timeout.
    """

    def __init__(
        self,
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
    ) -> None:
        _validate_config(failure_threshold, recovery_timeout, failure_window)
        self._failure_threshold = failure_threshold
        self._recovery_timeout = recovery_timeout
        self._failure_window = failure_window
        self._failure_predicate = failure_predicate
        self._fallback = fallback
        self._excluded_exceptions = excluded_exceptions or ()
        self._lock = threading.Lock()
        self._async_lock = asyncio.Lock()
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._failure_timestamps: deque = deque()
        self._opened_at: Optional[float] = None
        self._half_open_trial_available = False
        self._context_entered = False
        self.on_state_change = on_state_change
        self.on_failure = on_failure
        self.on_success = on_success
        self.on_open = on_open
        self.on_close = on_close
        self.on_half_open = on_half_open

    def __enter__(self) -> "CircuitBreaker":
        """Context manager: the block counts as one logical call. Exception in block = failure, then re-raised."""
        now = get_time()
        with self._lock:
            self._maybe_transition_open_to_half_open(now)
            if self._state == CircuitState.OPEN:
                raise CircuitBreakerOpenError(state=self._state)
            if self._state == CircuitState.HALF_OPEN and not self._half_open_trial_available:
                raise CircuitBreakerOpenError(state=self._state)
            if self._state == CircuitState.HALF_OPEN:
                self._half_open_trial_available = False
            self._context_entered = True
        return self

    def __exit__(
        self,
        exc_type: Optional[type],
        exc_val: Optional[BaseException],
        exc_tb: Any,
    ) -> bool:
        with self._lock:
            if self._context_entered:
                if exc_type is not None and exc_val is not None:
                    self._record_failure(exc_val, get_time())
                else:
                    self._record_success()
                self._context_entered = False
        return False

    async def __aenter__(self) -> "CircuitBreaker":
        """Async context manager: the block counts as one logical call."""
        now = get_time()
        async with self._async_lock:
            self._maybe_transition_open_to_half_open(now)
            if self._state == CircuitState.OPEN:
                raise CircuitBreakerOpenError(state=self._state)
            if self._state == CircuitState.HALF_OPEN and not self._half_open_trial_available:
                raise CircuitBreakerOpenError(state=self._state)
            if self._state == CircuitState.HALF_OPEN:
                self._half_open_trial_available = False
            self._context_entered = True
        return self

    async def __aexit__(
        self,
        exc_type: Optional[type],
        exc_val: Optional[BaseException],
        exc_tb: Any,
    ) -> bool:
        with self._lock:
            if self._context_entered:
                if exc_type is not None and exc_val is not None:
                    self._record_failure(exc_val, get_time())
                else:
                    self._record_success()
                self._context_entered = False
        return False

    @property
    def state(self) -> CircuitState:
        """Current circuit state (read-only)."""
        return self._state

    @property
    def failure_count(self) -> int:
        """Current failure count (read-only). Consecutive mode: count; sliding window: number in window."""
        with self._lock:
            if self._failure_window is not None:
                now = get_time()
                return sum(
                    1 for t in self._failure_timestamps
                    if now - t <= self._failure_window
                )
            return self._failure_count

    def reset(self) -> None:
        """Force state to CLOSED and clear failure count / window."""
        with self._lock:
            old = self._state
            self._state = CircuitState.CLOSED
            self._failure_count = 0
            self._failure_timestamps.clear()
            self._opened_at = None
            self._half_open_trial_available = False
            if old != CircuitState.CLOSED:
                self._emit_state_change(old, CircuitState.CLOSED)
                self._emit_on_close()

    def call(self, func: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        """
        Run func(*args, **kwargs) through the circuit. When OPEN, raises
        CircuitBreakerOpenError or calls fallback if configured.
        """
        now = get_time()
        with self._lock:
            self._maybe_transition_open_to_half_open(now)
            if self._state == CircuitState.OPEN:
                if self._fallback is not None:
                    return self._fallback(*args, **kwargs)
                raise CircuitBreakerOpenError(state=self._state)
            if self._state == CircuitState.HALF_OPEN:
                if not self._half_open_trial_available:
                    if self._fallback is not None:
                        return self._fallback(*args, **kwargs)
                    raise CircuitBreakerOpenError(state=self._state)
                self._half_open_trial_available = False
        try:
            result = func(*args, **kwargs)
        except BaseException as e:
            with self._lock:
                self._record_failure(e, now)
            raise
        with self._lock:
            self._record_success()
        return result

    def __call__(self, func: F) -> F:
        """Use the breaker as a decorator: @breaker."""
        if asyncio.iscoroutinefunction(func):
            @functools.wraps(func)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                return await self.call_async(func, *args, **kwargs)
            return async_wrapper  # type: ignore[return-value]
        else:
            @functools.wraps(func)
            def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
                return self.call(func, *args, **kwargs)
            return sync_wrapper  # type: ignore[return-value]

    async def call_async(
        self, func: Callable[..., Any], *args: Any, **kwargs: Any
    ) -> Any:
        """
        Run awaitable func(*args, **kwargs) through the circuit. When OPEN,
        raises CircuitBreakerOpenError or calls fallback if configured.
        """
        now = get_time()
        async with self._async_lock:
            self._maybe_transition_open_to_half_open(now)
            if self._state == CircuitState.OPEN:
                if self._fallback is not None:
                    return self._fallback(*args, **kwargs)
                raise CircuitBreakerOpenError(state=self._state)
            if self._state == CircuitState.HALF_OPEN:
                if not self._half_open_trial_available:
                    if self._fallback is not None:
                        return self._fallback(*args, **kwargs)
                    raise CircuitBreakerOpenError(state=self._state)
                self._half_open_trial_available = False
        try:
            result = await func(*args, **kwargs)
        except BaseException as e:
            with self._lock:
                self._record_failure(e, now)
            raise
        with self._lock:
            self._record_success()
        return result

    def _maybe_transition_open_to_half_open(self, now: float) -> None:
        if self._state != CircuitState.OPEN or self._opened_at is None:
            return
        if now - self._opened_at >= self._recovery_timeout:
            old = self._state
            self._state = CircuitState.HALF_OPEN
            self._half_open_trial_available = True
            self._opened_at = None
            self._emit_state_change(old, self._state)
            self._emit_on_half_open()

    def _record_failure(self, exc: BaseException, now: float) -> None:
        if self._excluded_exceptions and isinstance(exc, self._excluded_exceptions):
            return
        if self._failure_predicate is not None and not self._failure_predicate(exc):
            return
        self._failure_count += 1
        if self._failure_window is not None:
            self._failure_timestamps.append(now)
            while self._failure_timestamps and now - self._failure_timestamps[0] > self._failure_window:
                self._failure_timestamps.popleft()
            count = len(self._failure_timestamps)
        else:
            count = self._failure_count
        self._emit_on_failure()
        if count >= self._failure_threshold:
            old = self._state
            self._state = CircuitState.OPEN
            self._opened_at = now
            self._emit_state_change(old, self._state)
            self._emit_on_open()

    def _record_success(self) -> None:
        if self._failure_window is None:
            self._failure_count = 0
        self._emit_on_success()
        if self._state == CircuitState.HALF_OPEN:
            old = self._state
            self._state = CircuitState.CLOSED
            self._failure_count = 0
            self._failure_timestamps.clear()
            self._emit_state_change(old, self._state)
            self._emit_on_close()

    def _emit_state_change(self, old_state: CircuitState, new_state: CircuitState) -> None:
        if self.on_state_change is not None:
            self.on_state_change(old_state, new_state)

    def _emit_on_failure(self) -> None:
        if self.on_failure is not None:
            self.on_failure()

    def _emit_on_success(self) -> None:
        if self.on_success is not None:
            self.on_success()

    def _emit_on_open(self) -> None:
        if self.on_open is not None:
            self.on_open()

    def _emit_on_close(self) -> None:
        if self.on_close is not None:
            self.on_close()

    def _emit_on_half_open(self) -> None:
        if self.on_half_open is not None:
            self.on_half_open()
