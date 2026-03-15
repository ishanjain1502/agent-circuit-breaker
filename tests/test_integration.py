"""Integration test with a mock agent."""

import time
import unittest

from agent_circuit_breaker import CircuitBreaker, circuit_breaker
from agent_circuit_breaker.utils import set_time_func


class FakeTime:
    def __init__(self) -> None:
        self._t = 0.0

    def get(self) -> float:
        return self._t

    def advance(self, seconds: float) -> float:
        self._t += seconds
        return self._t


class MockAgent:
    """Simulates an agent that fails the first N calls then succeeds."""

    def __init__(self, fail_count: int = 0) -> None:
        self.call_count = 0
        self.fail_count = fail_count

    def run(self, task: str) -> str:
        self.call_count += 1
        if self.call_count <= self.fail_count:
            raise RuntimeError("Agent error")
        return f"result for {task}"


class TestIntegration(unittest.TestCase):
    def tearDown(self) -> None:
        set_time_func(time.monotonic)

    def test_breaker_with_mock_agent(self) -> None:
        fake = FakeTime()
        set_time_func(fake.get)
        agent = MockAgent(fail_count=2)
        breaker = CircuitBreaker(failure_threshold=2, recovery_timeout=5)

        with self.assertRaises(RuntimeError):
            breaker.call(agent.run, "task1")
        fake.advance(1)
        with self.assertRaises(RuntimeError):
            breaker.call(agent.run, "task2")
        self.assertEqual(breaker.state.value, "open")

        with self.assertRaises(Exception):
            breaker.call(agent.run, "task3")

        fake.advance(6)
        result = breaker.call(agent.run, "task4")
        self.assertEqual(result, "result for task4")
        self.assertEqual(breaker.state.value, "closed")

    def test_decorator_with_mock_agent(self) -> None:
        fake = FakeTime()
        set_time_func(fake.get)
        agent = MockAgent(fail_count=1)

        @circuit_breaker(failure_threshold=1, recovery_timeout=5)
        def run_agent(task: str) -> str:
            return agent.run(task)

        with self.assertRaises(RuntimeError):
            run_agent("task1")
        with self.assertRaises(Exception):
            run_agent("task2")

        fake.advance(6)
        self.assertEqual(run_agent("task3"), "result for task3")


if __name__ == "__main__":
    unittest.main()
