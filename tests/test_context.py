"""Tests for context manager (sync and async)."""

import asyncio
import unittest

from agent_circuit_breaker import CircuitBreaker, CircuitBreakerOpenError, CircuitState


class TestContextManager(unittest.TestCase):
    def test_sync_context_success(self) -> None:
        b = CircuitBreaker(failure_threshold=2, recovery_timeout=10)
        with b:
            x = 1
        self.assertEqual(b.state, CircuitState.CLOSED)
        self.assertEqual(b.failure_count, 0)

    def test_sync_context_failure(self) -> None:
        b = CircuitBreaker(failure_threshold=2, recovery_timeout=10)
        with self.assertRaises(ValueError):
            with b:
                raise ValueError("oops")
        self.assertEqual(b.state, CircuitState.CLOSED)
        self.assertEqual(b.failure_count, 1)

    def test_sync_context_open_raises_on_enter(self) -> None:
        b = CircuitBreaker(failure_threshold=1, recovery_timeout=10)
        with self.assertRaises(ValueError):
            with b:
                raise ValueError()
        self.assertEqual(b.state, CircuitState.OPEN)
        with self.assertRaises(CircuitBreakerOpenError):
            with b:
                pass


class TestContextManagerAsync(unittest.IsolatedAsyncioTestCase):
    async def test_async_context_success(self) -> None:
        b = CircuitBreaker(failure_threshold=2, recovery_timeout=10)
        async with b:
            x = 1
        self.assertEqual(b.state, CircuitState.CLOSED)

    async def test_async_context_failure(self) -> None:
        b = CircuitBreaker(failure_threshold=2, recovery_timeout=10)
        with self.assertRaises(ValueError):
            async with b:
                raise ValueError("oops")
        self.assertEqual(b.failure_count, 1)


if __name__ == "__main__":
    unittest.main()
