"""Tests for CircuitBreaker async support."""

import asyncio
import time
import unittest

from agent_circuit_breaker import CircuitBreaker, CircuitBreakerOpenError, CircuitState
from agent_circuit_breaker.utils import set_time_func


class TestCircuitBreakerAsync(unittest.IsolatedAsyncioTestCase):
    def tearDown(self) -> None:
        set_time_func(time.monotonic)

    async def test_call_async_success(self) -> None:
        b = CircuitBreaker(failure_threshold=2, recovery_timeout=10)

        async def ok() -> int:
            return 42

        self.assertEqual(await b.call_async(ok), 42)
        self.assertEqual(b.state, CircuitState.CLOSED)

    async def test_call_async_failure_opens(self) -> None:
        b = CircuitBreaker(failure_threshold=2, recovery_timeout=10)

        async def fail() -> None:
            raise ValueError("nope")

        with self.assertRaises(ValueError):
            await b.call_async(fail)
        self.assertEqual(b.state, CircuitState.CLOSED)
        self.assertEqual(b.failure_count, 1)

        with self.assertRaises(ValueError):
            await b.call_async(fail)
        self.assertEqual(b.state, CircuitState.OPEN)

        with self.assertRaises(CircuitBreakerOpenError):
            await b.call_async(ok := (lambda: asyncio.sleep(0, 1)))
        self.assertEqual(b.state, CircuitState.OPEN)

    async def test_call_async_open_raises(self) -> None:
        async def fail() -> None:
            raise ValueError()

        b = CircuitBreaker(failure_threshold=1, recovery_timeout=10)
        with self.assertRaises(ValueError):
            await b.call_async(fail)
        self.assertEqual(b.state, CircuitState.OPEN)
        with self.assertRaises(CircuitBreakerOpenError) as ctx:
            await b.call_async(lambda: asyncio.sleep(0, 1))
        self.assertEqual(ctx.exception.state, CircuitState.OPEN)


if __name__ == "__main__":
    unittest.main()
