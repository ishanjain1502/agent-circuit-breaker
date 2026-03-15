"""Time-based tests using mock clock."""

import time
import unittest

from agent_circuit_breaker import CircuitBreaker, CircuitBreakerOpenError, CircuitState
from agent_circuit_breaker.utils import set_time_func


class FakeTime:
    def __init__(self) -> None:
        self._t = 0.0

    def get(self) -> float:
        return self._t

    def advance(self, seconds: float) -> float:
        self._t += seconds
        return self._t


class TestTimeBased(unittest.TestCase):
    def setUp(self) -> None:
        set_time_func(time.monotonic)

    def tearDown(self) -> None:
        set_time_func(time.monotonic)

    def test_does_not_enter_half_open_before_recovery_timeout(self) -> None:
        fake = FakeTime()
        set_time_func(fake.get)
        b = CircuitBreaker(failure_threshold=1, recovery_timeout=5)

        def fail() -> None:
            raise ValueError()

        with self.assertRaises(ValueError):
            b.call(fail)
        self.assertEqual(b.state, CircuitState.OPEN)

        fake.advance(4)
        with self.assertRaises(CircuitBreakerOpenError):
            b.call(lambda: 1)
        self.assertEqual(b.state, CircuitState.OPEN)

        fake.advance(2)
        self.assertEqual(b.call(lambda: 1), 1)
        self.assertEqual(b.state, CircuitState.CLOSED)

    def test_half_open_trial_success_closes(self) -> None:
        fake = FakeTime()
        set_time_func(fake.get)
        b = CircuitBreaker(failure_threshold=1, recovery_timeout=5)

        def fail() -> None:
            raise ValueError()

        with self.assertRaises(ValueError):
            b.call(fail)
        fake.advance(6)
        self.assertEqual(b.call(lambda: 42), 42)
        self.assertEqual(b.state, CircuitState.CLOSED)
        self.assertEqual(b.failure_count, 0)


if __name__ == "__main__":
    unittest.main()
