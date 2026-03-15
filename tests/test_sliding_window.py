"""Tests for CircuitBreaker sliding window mode."""

import time
import unittest

from agent_circuit_breaker import CircuitBreaker, CircuitState
from agent_circuit_breaker.utils import set_time_func


class FakeTime:
    def __init__(self) -> None:
        self._t = 0.0

    def get(self) -> float:
        return self._t

    def advance(self, seconds: float) -> float:
        self._t += seconds
        return self._t


class TestSlidingWindow(unittest.TestCase):
    def setUp(self) -> None:
        set_time_func(time.monotonic)

    def tearDown(self) -> None:
        set_time_func(time.monotonic)

    def test_sliding_window_opens_after_threshold_in_window(self) -> None:
        fake = FakeTime()
        set_time_func(fake.get)
        # 3 failures in 10 second window opens
        b = CircuitBreaker(
            failure_threshold=3,
            recovery_timeout=5,
            failure_window=10.0,
        )

        def fail() -> None:
            raise ValueError()

        with self.assertRaises(ValueError):
            b.call(fail)
        fake.advance(1)
        with self.assertRaises(ValueError):
            b.call(fail)
        fake.advance(1)
        with self.assertRaises(ValueError):
            b.call(fail)
        self.assertEqual(b.state, CircuitState.OPEN)
        self.assertEqual(b.failure_count, 3)

    def test_sliding_window_old_failures_age_out(self) -> None:
        fake = FakeTime()
        set_time_func(fake.get)
        b = CircuitBreaker(
            failure_threshold=3,
            recovery_timeout=5,
            failure_window=5.0,
        )

        def fail() -> None:
            raise ValueError()

        with self.assertRaises(ValueError):
            b.call(fail)
        fake.advance(1)
        with self.assertRaises(ValueError):
            b.call(fail)
        self.assertEqual(b.failure_count, 2)
        self.assertEqual(b.state, CircuitState.CLOSED)
        fake.advance(6)
        self.assertEqual(b.failure_count, 0)
        with self.assertRaises(ValueError):
            b.call(fail)
        self.assertEqual(b.failure_count, 1)
        self.assertEqual(b.state, CircuitState.CLOSED)

    def test_sliding_window_success_does_not_clear_deque(self) -> None:
        fake = FakeTime()
        set_time_func(fake.get)
        b = CircuitBreaker(
            failure_threshold=3,
            recovery_timeout=5,
            failure_window=10.0,
        )

        def fail() -> None:
            raise ValueError()

        with self.assertRaises(ValueError):
            b.call(fail)
        fake.advance(1)
        b.call(lambda: 1)
        self.assertEqual(b.failure_count, 1)
        with self.assertRaises(ValueError):
            b.call(fail)
        self.assertEqual(b.failure_count, 2)


if __name__ == "__main__":
    unittest.main()
