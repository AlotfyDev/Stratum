<!-- Derived from: error_handling_recovery.md -->
# Error Handling & Recovery — Recovery Policy

## Recovery Policy

```python
class RecoveryPolicy:
    """
    Per-pipeline error handling configuration.
    Defines what strategies to attempt, in what order, with what limits.
    """
    pipeline_name: str
    max_retries: int = 3
    base_delay_seconds: float = 1.0
    max_delay_seconds: float = 60.0
    jitter: bool = True
    circuit_breaker_threshold: int = 5
    circuit_breaker_reset_seconds: float = 30.0
    fail_mode: FailMode = FailMode.FAIL_SAFE
    fallback_providers: list[str] = []
    excluded_categories: list[ErrorCategory] = []
    excluded_sources: list[ErrorSource] = []
```

<!-- End of section: Recovery Policy -->
