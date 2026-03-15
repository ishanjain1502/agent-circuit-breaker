"""Helpers for time and locks."""

import threading
import time
from typing import Callable

# Monotonic time for consistent behavior (e.g. in tests with mock clocks).
# Can be overridden for testing.
_time_func: Callable[[], float] = time.monotonic


def get_time() -> float:
    """Return current monotonic time in seconds."""
    return _time_func()


def set_time_func(func: Callable[[], float]) -> None:
    """Override time source (e.g. for tests). Not thread-safe."""
    global _time_func
    _time_func = func


def create_lock() -> threading.Lock:
    """Create a new threading lock (for sync code)."""
    return threading.Lock()
