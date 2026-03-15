"""Tests for circuit_breaker decorator and instance-as-decorator."""

import asyncio
import unittest

from agent_circuit_breaker import (
    CircuitBreaker,
    CircuitBreakerOpenError,
    CircuitState,
    circuit_breaker,
)


class TestDecorator(unittest.TestCase):
    def test_decorator_sync(self) -> None:
        @circuit_breaker(failure_threshold=2, recovery_timeout=10)
        def fn(x: int) -> int:
            if x < 0:
                raise ValueError("neg")
            return x * 2

        self.assertEqual(fn(1), 2)
        with self.assertRaises(ValueError):
            fn(-1)
        with self.assertRaises(ValueError):
            fn(-1)
        with self.assertRaises(CircuitBreakerOpenError):
            fn(1)

    def test_decorator_async(self) -> None:
        @circuit_breaker(failure_threshold=2, recovery_timeout=10)
        async def async_fn(x: int) -> int:
            if x < 0:
                raise ValueError("neg")
            return x * 2

        async def run() -> None:
            self.assertEqual(await async_fn(1), 2)
            with self.assertRaises(ValueError):
                await async_fn(-1)
            with self.assertRaises(ValueError):
                await async_fn(-1)
            with self.assertRaises(CircuitBreakerOpenError):
                await async_fn(1)

        asyncio.run(run())

    def test_instance_as_decorator(self) -> None:
        breaker = CircuitBreaker(failure_threshold=2, recovery_timeout=10)

        @breaker
        def fn(x: int) -> int:
            if x < 0:
                raise ValueError("neg")
            return x * 2

        self.assertEqual(fn(1), 2)
        with self.assertRaises(ValueError):
            fn(-1)
        with self.assertRaises(ValueError):
            fn(-1)
        self.assertEqual(breaker.state, CircuitState.OPEN)
        with self.assertRaises(CircuitBreakerOpenError):
            fn(1)


if __name__ == "__main__":
    unittest.main()
