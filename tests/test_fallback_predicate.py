"""Tests for fallback and failure_predicate / excluded_exceptions."""

import unittest

from agent_circuit_breaker import CircuitBreaker, CircuitBreakerOpenError, CircuitState


class TestFallback(unittest.TestCase):
    def test_fallback_called_when_open(self) -> None:
        def fallback(*args: int, **kwargs: int) -> str:
            return "fallback"

        b = CircuitBreaker(
            failure_threshold=1,
            recovery_timeout=10,
            fallback=fallback,
        )

        def fail() -> None:
            raise ValueError()

        with self.assertRaises(ValueError):
            b.call(fail)
        self.assertEqual(b.state, CircuitState.OPEN)
        self.assertEqual(b.call(lambda: 42), "fallback")

    def test_excluded_exceptions_do_not_count(self) -> None:
        b = CircuitBreaker(
            failure_threshold=2,
            recovery_timeout=10,
            excluded_exceptions=(ValueError,),
        )

        def raise_value() -> None:
            raise ValueError()

        with self.assertRaises(ValueError):
            b.call(raise_value)
        with self.assertRaises(ValueError):
            b.call(raise_value)
        self.assertEqual(b.state, CircuitState.CLOSED)
        self.assertEqual(b.failure_count, 0)

    def test_failure_predicate_filters(self) -> None:
        def only_rate_limit(exc: BaseException) -> bool:
            return "rate limit" in str(exc).lower()

        b = CircuitBreaker(
            failure_threshold=2,
            recovery_timeout=10,
            failure_predicate=only_rate_limit,
        )

        def raise_other() -> None:
            raise ValueError("other")

        def raise_rate_limit() -> None:
            raise ValueError("rate limit exceeded")

        with self.assertRaises(ValueError):
            b.call(raise_other)
        self.assertEqual(b.failure_count, 0)

        with self.assertRaises(ValueError):
            b.call(raise_rate_limit)
        self.assertEqual(b.failure_count, 1)


class TestEvents(unittest.TestCase):
    def test_on_state_change_called(self) -> None:
        events: list = []

        def on_change(old: CircuitState, new: CircuitState) -> None:
            events.append((old, new))

        b = CircuitBreaker(
            failure_threshold=1,
            recovery_timeout=10,
            on_state_change=on_change,
        )
        def fail() -> None:
            raise ValueError()

        with self.assertRaises(ValueError):
            b.call(fail)
        self.assertIn((CircuitState.CLOSED, CircuitState.OPEN), events)


if __name__ == "__main__":
    unittest.main()
