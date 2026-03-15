# Changelog

## 0.1.0 (unreleased)

- Initial release.
- CircuitBreaker with states CLOSED, OPEN, HALF_OPEN.
- Consecutive and sliding-window failure counting.
- Sync `call()` and async `call_async()`.
- Decorator `@circuit_breaker(...)` and instance-as-decorator `@breaker`.
- Sync and async context managers (`with breaker` / `async with breaker`).
- Configuration: failure_threshold, recovery_timeout, failure_window, failure_predicate, fallback, excluded_exceptions.
- Events: on_state_change, on_failure, on_success, on_open, on_close, on_half_open.
- CircuitBreakerOpenError with optional state attribute.
- Python 3.9+, zero dependencies.
