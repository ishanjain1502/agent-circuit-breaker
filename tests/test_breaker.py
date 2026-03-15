"""Unit tests for CircuitBreaker state transitions and failure counting."""

import time
import unittest

from agent_circuit_breaker import CircuitBreaker, CircuitBreakerOpenError, CircuitState
from agent_circuit_breaker.utils import set_time_func


class FakeTime:
    """Linear fake time for tests."""

    def __init__(self) -> None:
        self._t = 0.0

    def get(self) -> float:
        return self._t

    def advance(self, seconds: float = 0.0) -> float:
        self._t += seconds
        return self._t


class TestCircuitBreaker(unittest.TestCase):
    def setUp(self) -> None:
        set_time_func(time.monotonic)

    def tearDown(self) -> None:
        set_time_func(time.monotonic)

    def test_initial_state(self) -> None:
        b = CircuitBreaker(failure_threshold=2, recovery_timeout=10)
        self.assertEqual(b.state, CircuitState.CLOSED)
        self.assertEqual(b.failure_count, 0)

    def test_success_does_not_open(self) -> None:
        b = CircuitBreaker(failure_threshold=2, recovery_timeout=10)

        def ok() -> int:
            return 42

        self.assertEqual(b.call(ok), 42)
        self.assertEqual(b.state, CircuitState.CLOSED)
        self.assertEqual(b.failure_count, 0)

    def test_consecutive_failures_opens_circuit(self) -> None:
        b = CircuitBreaker(failure_threshold=2, recovery_timeout=10)

        def fail() -> None:
            raise ValueError("nope")

        with self.assertRaises(ValueError):
            b.call(fail)
        self.assertEqual(b.state, CircuitState.CLOSED)
        self.assertEqual(b.failure_count, 1)

        with self.assertRaises(ValueError):
            b.call(fail)
        self.assertEqual(b.state, CircuitState.OPEN)
        self.assertEqual(b.failure_count, 2)

        with self.assertRaises(CircuitBreakerOpenError):
            b.call(lambda: 1)
        self.assertEqual(b.state, CircuitState.OPEN)

    def test_open_raises_circuit_breaker_open_error(self) -> None:
        def fail() -> None:
            raise ValueError()

        b = CircuitBreaker(failure_threshold=1, recovery_timeout=10)
        with self.assertRaises(ValueError):
            b.call(fail)
        self.assertEqual(b.state, CircuitState.OPEN)
        with self.assertRaises(CircuitBreakerOpenError) as ctx:
            b.call(lambda: 1)
        self.assertEqual(ctx.exception.state, CircuitState.OPEN)

    def test_reset_closes_circuit(self) -> None:
        def fail() -> None:
            raise ValueError()

        b = CircuitBreaker(failure_threshold=1, recovery_timeout=10)
        with self.assertRaises(ValueError):
            b.call(fail)
        self.assertEqual(b.state, CircuitState.OPEN)
        b.reset()
        self.assertEqual(b.state, CircuitState.CLOSED)
        self.assertEqual(b.failure_count, 0)
        self.assertEqual(b.call(lambda: 42), 42)

    def test_half_open_after_recovery_timeout(self) -> None:
        def fail() -> None:
            raise ValueError()

        fake = FakeTime()
        set_time_func(fake.get)
        b = CircuitBreaker(failure_threshold=1, recovery_timeout=5)
        with self.assertRaises(ValueError):
            b.call(fail)
        self.assertEqual(b.state, CircuitState.OPEN)
        fake.advance(6)
        self.assertEqual(b.call(lambda: 100), 100)
        self.assertEqual(b.state, CircuitState.CLOSED)
        self.assertEqual(b.failure_count, 0)

    def test_half_open_failure_returns_to_open(self) -> None:
        def fail() -> None:
            raise ValueError()

        fake = FakeTime()
        set_time_func(fake.get)
        b = CircuitBreaker(failure_threshold=1, recovery_timeout=5)
        with self.assertRaises(ValueError):
            b.call(fail)
        self.assertEqual(b.state, CircuitState.OPEN)
        fake.advance(6)
        with self.assertRaises(ValueError):
            b.call(fail)
        self.assertEqual(b.state, CircuitState.OPEN)

    def test_config_validation(self) -> None:
        with self.assertRaises(ValueError) as ctx:
            CircuitBreaker(failure_threshold=0, recovery_timeout=1)
        self.assertIn("failure_threshold", str(ctx.exception))
        with self.assertRaises(ValueError) as ctx:
            CircuitBreaker(failure_threshold=1, recovery_timeout=0)
        self.assertIn("recovery_timeout", str(ctx.exception))
        with self.assertRaises(ValueError) as ctx:
            CircuitBreaker(failure_threshold=1, recovery_timeout=1, failure_window=0)
        self.assertIn("failure_window", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
