# Agent Circuit Breaker Library

---

## Overview

This library provides a **circuit breaker pattern** specifically designed for agent-based systems. It monitors failures (e.g., retries, exceptions, timeouts) in agent calls and temporarily disables expensive operations when a threshold is exceeded, allowing the system to recover and save resources.

**Key characteristics:**
- Lightweight and easy to integrate with existing agent code
- Supports both **synchronous** and **asynchronous** workflows

**How to use this plan:** This document is for both AI (implementing step-by-step) and human developers (reviewing and building). **Decisions** is the single source of truth; when any other section conflicts with Decisions, the other section must be updated to match. Implementation Details and API Design must align with Decisions.

**At a glance:**
- **Scope:** Circuit breaker for agent/LLM calls—monitors failures and temporarily disables expensive operations when a threshold is exceeded.
- **Main APIs:** Decorator (`@circuit_breaker`), context manager (`with breaker` / `async with breaker`), class-based (`breaker.call()` / `breaker.call_async()`).
- **Convention:** Decisions = single source of truth for design choices.

---

## Core Concepts

### Circuit States

The circuit breaker has three states:

| State       | Description |
|------------|-------------|
| **CLOSED** | Normal operation. Calls are allowed. Failures are counted. |
| **OPEN**   | Calls are blocked immediately for a cooldown period. A `CircuitBreakerOpenError` is raised or a fallback is returned. |
| **HALF_OPEN** | After the cooldown, a single trial call is allowed. If it succeeds, the breaker resets to CLOSED. If it fails, it returns to OPEN with another cooldown. |

**State machine:**

```mermaid
stateDiagram-v2
    direction LR
    CLOSED --> OPEN: failure_count >= threshold
    OPEN --> HALF_OPEN: recovery_timeout elapsed
    HALF_OPEN --> CLOSED: trial call succeeds
    HALF_OPEN --> OPEN: trial call fails
```

### Failure Threshold

- Can be based on **consecutive failures** (simple counter) or a **sliding time window** (e.g., 5 failures in the last 60 seconds).
- Configurable per breaker instance.

### Cooldown Period

- Time (in seconds) the breaker stays **OPEN** before transitioning to **HALF_OPEN**.
- Configurable.

### Failure Detection

- **By default:** Any exception raised by the wrapped function is considered a failure.
- **Custom:** Users can provide a custom *failure predicate* (callable that takes the exception and returns a boolean) to define what constitutes a failure. In v1, only exceptions are considered—return-value predicates are out of scope. See **Decisions** for v1 scope.

---

## Decisions

The following design decisions are fixed for the library. Update this section when choices change.

### Failure definition

| Decision | Choice | Notes |
|----------|--------|--------|
| **Exception vs return value** | Exception-only in v1. Return-value predicates (e.g. empty or invalid response = failure) are out of scope for the initial release. | Keeps the API simple. Users can wrap the call and raise on bad return values if needed. |
| **Failure predicate signature** | `Callable[[BaseException], bool]`. Invoked only when the wrapped call raises; return value is not passed. | Aligns with exception-only failure in v1. |

### Half-open concurrency

| Decision | Choice | Notes |
|----------|--------|--------|
| **Trial call in HALF_OPEN** | Only the first caller in HALF_OPEN gets the trial; others receive `CircuitBreakerOpenError` (or fallback) without executing the call. | Implement with a lock (sync) or asyncio lock (async) so exactly one trial runs. |

### Context manager

| Decision | Choice | Notes |
|----------|--------|--------|
| **Scope** | The entire block counts as a single logical call. | One success or one failure per `with` / `async with` block. |
| **On exception** | The exception is recorded as a failure, then re-raised. | Context manager does not swallow exceptions. |

### Fallback

| Decision | Choice | Notes |
|----------|--------|--------|
| **Arguments** | Fallback receives the same `*args, **kwargs` as the original call. The exception that opened the circuit is not passed. | Keeps fallback signature simple. Context (e.g. last exception) can be added in a later version if needed. |
| **Fallback raises** | Propagate the fallback’s exception as-is; do not wrap in `CircuitBreakerOpenError`. | Caller can distinguish “circuit open” vs “fallback failed”. |

### Exception handling order

| Decision | Choice | Notes |
|----------|--------|--------|
| **excluded_exceptions vs failure_predicate** | First check `excluded_exceptions`. If the exception is in that tuple, do not count as failure and re-raise. Otherwise, if `failure_predicate` is set, use it; if not, treat as failure. | Document this order in the public API and docstrings. |

### Timeout

| Decision | Choice | Notes |
|----------|--------|--------|
| **Call timeout** | No built-in `call_timeout` in v1. Users apply their own timeout (e.g. `asyncio.wait_for`, `signal`, or threading timeout) and let the breaker see the resulting exception. | Reduces scope; timeout behavior stays explicit at the call site. |

### State and control

| Decision | Choice | Notes |
|----------|--------|--------|
| **State introspection** | Expose read-only: `state`, `failure_count`, and (if using sliding window) last failure time or equivalent. | Supports tests, dashboards, and debugging. |
| **Manual reset** | Provide `reset()` to force state to CLOSED and clear failure count / window. | Allows operators to close the circuit after fixing upstream. |

### Sliding window

| Decision | Choice | Notes |
|----------|--------|--------|
| **On success** | Reset consecutive failure count to 0. Do not clear the timestamp deque; let entries age out. | Success does not erase history; recent failures still affect the window until they expire. |

### Naming and packaging

| Decision | Choice | Notes |
|----------|--------|--------|
| **Cooldown parameter** | Use `recovery_timeout` in the public API. Use “cooldown” only in docs as a synonym. | Single name in code; “cooldown” is acceptable in prose. |
| **Packaging** | Use `pyproject.toml` (PEP 517/518); include `setup.py` only if needed for legacy tooling. | Prefer modern packaging. |

### Compatibility

| Decision | Choice | Notes |
|----------|--------|--------|
| **Python version** | Support Python 3.9+. | Balance between type hints and adoption. |
| **Dependencies** | Zero dependencies for core library. Optional features (e.g. Redis persistence) may introduce optional extras. | Keeps the core easy to adopt and audit. |

### Decorator and logging

| Decision | Choice | Notes |
|----------|--------|--------|
| **Instance as decorator** | Support using a `CircuitBreaker` instance as a decorator (e.g. `@breaker`) so one breaker can be shared across multiple functions. | Enables one circuit per logical dependency. |
| **Built-in logging** | No built-in logger. Rely on `on_state_change`, `on_failure`, etc. for logging and metrics. | Keeps the library free of logging configuration; users attach their own logger in callbacks. |

---

## API Design

### 1. Decorator (Sync/Async)

The primary interface is a decorator that wraps agent functions or methods.

```python
from agent_circuit_breaker import circuit_breaker

@circuit_breaker(failure_threshold=5, recovery_timeout=60)
def call_llm(prompt: str) -> str:
    # ... existing code ...
    pass

@circuit_breaker(failure_threshold=3, recovery_timeout=30)
async def async_call_llm(prompt: str) -> str:
    # ... existing async code ...
    pass
```

### 2. Context Manager

For more granular control, users can wrap specific code blocks.

```python
from agent_circuit_breaker import CircuitBreaker

breaker = CircuitBreaker(failure_threshold=5, recovery_timeout=60)

with breaker:
    result = agent.run(task)
```

### 3. Class-based Wrapper

Users can create a breaker instance and call it explicitly.

```python
breaker = CircuitBreaker(failure_threshold=5, recovery_timeout=60)

def protected_call():
    try:
        return breaker.call(agent_function, arg1, arg2)
    except CircuitBreakerOpenError:
        return "Service unavailable"
```

### 4. Async Context Manager & Call

Async versions must be provided as well.

```python
async with breaker:
    result = await agent.run_async(task)

# or
result = await breaker.call_async(async_agent_function, arg)
```

### 5. Configuration Parameters

| Parameter            | Type | Default | Description |
|----------------------|------|---------|-------------|
| `failure_threshold`  | `int` | `5` | Number of failures to open the circuit. |
| `recovery_timeout`   | `float` | `60` | Seconds to stay open. |
| `failure_window`     | `Optional[float]` | — | If provided, uses a sliding time window (seconds) to count failures. If `None`, uses consecutive failures. |
| `failure_predicate`  | `Optional[Callable[[BaseException], bool]]` | — | Custom function to determine if an exception should count as a failure; invoked only when the wrapped call raises. If not provided, all exceptions count. |
| `fallback`           | `Optional[Callable]` | — | Function to call when circuit is open, instead of raising an exception. |
| `excluded_exceptions` | `Optional[Tuple[Exception]]` | — | Exceptions that should **NOT** trip the circuit. |

### 6. Events & Monitoring

The breaker should expose hooks for logging/metrics:

| Hook               | Description |
|--------------------|-------------|
| `on_state_change`  | Callback when state changes. |
| `on_failure`       | Callback on each failure. |
| `on_success`       | Callback on each success. |
| `on_open`          | Callback when circuit opens. |
| `on_close`         | Callback when circuit closes. |
| `on_half_open`     | Callback when circuit enters half-open. |

These can be set via parameters or methods.

### 7. Error contract

**CircuitBreakerOpenError:** Extends `Exception`. Raised when a call is attempted while the circuit is **OPEN** (and no fallback is used). The message should indicate that the circuit is open. Optionally expose a `state` attribute (e.g. `CircuitState.OPEN`) for logging or diagnostics.

---

## Integration with Existing Agents

The library is designed to be **non-invasive**. Users can:

- Decorate their agent's primary call method (e.g., `agent.run`).
- Wrap calls inside the agent logic using context managers.
- For frameworks like **LangChain**, wrap the LLM call function.

**Example with LangChain:**

```python
from langchain.llms import OpenAI
from agent_circuit_breaker import circuit_breaker

llm = OpenAI(model="text-davinci-003")

@circuit_breaker(failure_threshold=3, recovery_timeout=60)
def safe_llm_call(prompt: str) -> str:
    return llm(prompt)

# Then use safe_llm_call in the agent.
```

---

## Implementation Details

### State Management

- The breaker maintains its current state, failure count, and last failure timestamps (if using time window).
- **Thread-safety:** Use `asyncio.Lock` for async code and `threading.Lock` for sync code to protect state mutations.
- **Time handling:** Use `time.time()` for sync, `asyncio.get_event_loop().time()` for async, or a monotonic clock.

### Failure Counting Modes

**Consecutive failures:**

- Increment counter on failure, reset on success.
- When counter ≥ threshold, open circuit.

**Sliding time window:**

- Maintain a `deque` of failure timestamps.
- On failure: append current time and remove timestamps older than window.
- If length ≥ threshold, open circuit.
- On success: reset consecutive failure count to 0; do **not** clear the deque—entries age out. (See Decisions > Sliding window.)

### Half-Open Logic

- After `recovery_timeout` seconds in **OPEN**, transition to **HALF_OPEN**.
- In **HALF_OPEN**, only the first caller gets the trial; others receive `CircuitBreakerOpenError` (or fallback) without executing the call. (See Decisions > Half-open concurrency.)
- For that single trial: if it **succeeds** → transition to **CLOSED** and reset failure count; if it **fails** → transition back to **OPEN** and restart cooldown.

### Exception Handling

- If the circuit is **OPEN:** raise `CircuitBreakerOpenError` (or call fallback).
- In **CLOSED** or **HALF_OPEN:** execute the wrapped function.
- If an exception occurs and matches failure criteria: record failure and possibly open circuit.

### Async Support

- Use `asyncio` primitives.
- The decorator should detect if the function is async and return an async wrapper.
- Provide both sync and async context managers.

### Fallback Mechanism

- If `fallback` is provided, when circuit is **OPEN**, call the fallback function with the same arguments and return its result instead of raising.
- The fallback should be a callable that accepts the same args/kwargs as the original function.

### Configuration Validation

- Ensure `failure_threshold > 0`.
- Ensure `recovery_timeout > 0`.
- If `failure_window` is provided, it must be `> 0`.

---

## Example Usage

### Basic Sync Decorator

```python
import time
from agent_circuit_breaker import circuit_breaker

@circuit_breaker(failure_threshold=2, recovery_timeout=5)
def unreliable_service(x):
    if x < 0:
        raise ValueError("Negative input")
    return x * 2

# Simulate failures
for i in range(-2, 3):
    try:
        print(unreliable_service(i))
    except Exception as e:
        print(f"Error: {e}")
```

### Async Context Manager

```python
import asyncio
from agent_circuit_breaker import CircuitBreaker

async def main():
    breaker = CircuitBreaker(failure_threshold=3, recovery_timeout=10)
    async with breaker:
        result = await some_async_agent_call()
        print(result)
```

### Custom Failure Predicate

```python
def is_rate_limit_error(exc):
    return isinstance(exc, Exception) and "rate limit" in str(exc).lower()

@circuit_breaker(failure_threshold=5, recovery_timeout=60, failure_predicate=is_rate_limit_error)
def call_api():
    # ...
    pass
```

### Using Fallback

```python
def fallback_response(*args, **kwargs):
    return "Service temporarily unavailable, please try later."

@circuit_breaker(failure_threshold=3, recovery_timeout=30, fallback=fallback_response)
def important_service():
    # ...
    pass
```

### Monitoring with Callbacks

```python
def log_state_change(old_state, new_state):
    print(f"Circuit changed from {old_state} to {new_state}")

breaker = CircuitBreaker(failure_threshold=5, recovery_timeout=60)
breaker.on_state_change = log_state_change
```

---

## Testing Considerations

- **Unit tests** for state transitions.
- **Concurrency tests** to ensure thread/async safety.
- **Time-based tests** using mock clocks.
- **Integration tests** with mock agents.

---

## Optional Advanced Features

| Feature | Description |
|--------|-------------|
| **Persistence** | Store circuit state in Redis or a database to share across multiple instances. |
| **Metrics integration** | Export Prometheus metrics. |
| **Dynamic configuration** | Allow updating threshold/timeout at runtime. |
| **Bulkhead isolation** | Combine with semaphores to limit concurrent calls. |

---

## Project Structure

```
agent_circuit_breaker/
├── __init__.py
├── breaker.py          # Core CircuitBreaker class
├── decorators.py       # sync/async decorators
├── context.py          # sync/async context managers
├── exceptions.py       # CircuitBreakerOpenError
├── utils.py            # helpers (time, locks)
└── types.py            # type hints, enums
tests/
└── ...
pyproject.toml         # Primary packaging (PEP 517/518). setup.py only if needed for legacy tooling.
README.md
```

Python 3.9+, zero dependencies for the core library (see Decisions > Compatibility).

---

## Versioning and release

- **Versioning:** Use SemVer (e.g. 0.x for initial releases; 1.0 when the public API is stable).
- **Release criteria for v1 (or 0.1):** All items from Implementation phases Phase 1–3 are done; test suite passing; README and docstrings for the public API; no known blocking bugs.
- **Changelog:** Maintain a CHANGELOG (or equivalent) for notable and breaking changes.

---

## Non-goals (v1)

- **Return-value failure predicates** — Only exception-based failures in v1; users can wrap the call and raise on bad return values.
- **Built-in call timeout** — Users apply their own timeout (e.g. `asyncio.wait_for`); the breaker sees the resulting exception.
- **Persistence, Prometheus, dynamic config, bulkhead** — Remain optional or future work (see Optional Advanced Features).

---

## Implementation phases

When implementing, follow the phase order below and resolve any ambiguity by consulting **Decisions**.

**Phase 1 – Core**

- CircuitBreaker class; states (CLOSED, OPEN, HALF_OPEN); consecutive failure counting; sync only; `call()`; thread-safe with `threading.Lock`; config validation; `CircuitBreakerOpenError`; read-only `state`, `failure_count`, and `reset()`.
- **Acceptance:** Unit tests for state transitions and failure counting; no async yet.

**Phase 2 – Async and sliding window**

- Async support; `asyncio.Lock`; `call_async()`; sliding window (deque, age-out, on-success behavior per Decisions); monotonic/time handling.
- **Acceptance:** Async unit tests; sliding-window unit tests; concurrency tests (sync and async).

**Phase 3 – API surface**

- Decorator (sync + async, auto-detect); context managers (sync and async, one logical call per block, exception = failure then re-raise); instance as decorator; fallback; `excluded_exceptions` and `failure_predicate` (order per Decisions); events (on_state_change, on_failure, on_success, on_open, on_close, on_half_open).
- **Acceptance:** Decorator and context manager examples run; fallback and predicate tests; event callback tests.

**Phase 4 – Polish**

- pyproject.toml; README and usage docs; docstrings; time-based tests (e.g. mock clock); integration test with a mock agent.
- **Acceptance:** Package installable; docs cover main use cases; all tests pass.
