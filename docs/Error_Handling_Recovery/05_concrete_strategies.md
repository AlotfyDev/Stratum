<!-- Derived from: error_handling_recovery.md -->
# Error Handling & Recovery — Concrete Recovery Strategies

### RetryStrategy

Implements **exponential backoff with jitter** for transient errors.

```python
class RetryStrategy(RecoveryStrategy):
    """
    Retry with exponential backoff + jitter.
    Suitable for: network timeouts, filesystem transient errors,
    persistence write conflicts, API rate limits.
    """
    name: str = "retry"
    priority: int = 10
    max_retries: int = 3
    base_delay: float = 1.0
    max_delay: float = 60.0
    jitter_range: float = 0.1  # ±10% jitter
    
    def can_handle(self, error: ErrorRecord, policy: RecoveryPolicy) -> bool:
        # Handle transient errors from any source
        return error.severity in (ErrorSeverity.RECOVERABLE, ErrorSeverity.WARNING)
    
    def execute(self, error: ErrorRecord, policy: RecoveryPolicy) -> str:
        for attempt in range(self.max_retries):
            delay = self._compute_delay(attempt)
            time.sleep(delay)
            try:
                # Re-execute the failed operation
                success = self._reinvoke(error)
                if success:
                    return "success"
            except Exception as e:
                error.retry_count = attempt + 1
                if attempt == self.max_retries - 1:
                    return "failed"
        return "failed"
    
    def _compute_delay(self, attempt: int) -> float:
        delay = min(self.base_delay * (2 ** attempt), self.max_delay)
        if self.jitter_range:
            jitter = random.uniform(-self.jitter_range, self.jitter_range) * delay
            delay += jitter
        return max(0.1, delay)
    
    def _reinvoke(self, error: ErrorRecord) -> bool:
        """Re-invoke the original operation based on error context."""
        ...
    
    def reset(self) -> None:
        pass
```

### CircuitBreaker

Implements the **circuit breaker pattern** (closed → open → half-open) to prevent repeated failures of the same operation.

```python
class CircuitBreaker(RecoveryStrategy):
    """
    Circuit Breaker pattern.
    States: CLOSED → OPEN (after N failures) → HALF_OPEN (after reset timeout).
    Suitable for: persistent network failures, model unavailability,
    filesystem permission denials that won't self-resolve.
    """
    name: str = "circuit_breaker"
    priority: int = 20
    
    failure_threshold: int = 5
    reset_timeout: float = 30.0
    half_open_max_retries: int = 2
    
    _state: str = "closed"          # closed, open, half_open
    _failure_count: int = 0
    _last_failure_time: Optional[datetime] = None
    _state_changed_at: Optional[datetime] = None
    
    def can_handle(self, error: ErrorRecord, policy: RecoveryPolicy) -> bool:
        if self._state == "closed":
            return True
        if self._state == "open":
            # Check if reset timeout has elapsed
            if self._state_changed_at:
                elapsed = (datetime.utcnow() - self._state_changed_at).total_seconds()
                if elapsed >= self.reset_timeout:
                    self._state = "half_open"
                    self._state_changed_at = datetime.utcnow()
                    return True
            return False
        if self._state == "half_open":
            return True
        return False
    
    def execute(self, error: ErrorRecord, policy: RecoveryPolicy) -> str:
        try:
            outcome = self._attempt_operation(error)
            if outcome == "success":
                self._on_success()
                return "success"
            else:
                self._on_failure()
                return "failed"
        except Exception:
            self._on_failure()
            return "failed"
    
    def _on_success(self) -> None:
        self._state = "closed"
        self._failure_count = 0
        self._state_changed_at = None
    
    def _on_failure(self) -> None:
        self._failure_count += 1
        self._last_failure_time = datetime.utcnow()
        if self._failure_count >= self.failure_threshold:
            self._state = "open"
            self._state_changed_at = datetime.utcnow()
    
    def _attempt_operation(self, error: ErrorRecord) -> str:
        ...
    
    def reset(self) -> None:
        self._state = "closed"
        self._failure_count = 0
        self._last_failure_time = None
        self._state_changed_at = None
```

### FallbackHandler

Provides **degraded-mode operation** by returning default values when primary operations fail.

```python
class FallbackHandler(RecoveryStrategy):
    """
    Fallback strategy — return default/fallback values when primary operation fails.
    Suitable for: missing content, embedding unavailability, query failures.
    """
    name: str = "fallback"
    priority: int = 30
    
    default_providers: dict[str, Callable[[], Any]] = {}
    
    def can_handle(self, error: ErrorRecord, policy: RecoveryPolicy) -> bool:
        return policy.fail_mode == FailMode.FAIL_SAFE
    
    def execute(self, error: ErrorRecord, policy: RecoveryPolicy) -> str:
        provider_key = error.context.get("fallback_key", error.category.value)
        provider = self.default_providers.get(provider_key)
        if provider:
            try:
                fallback_value = provider()
                # Store fallback in error context for caller to retrieve
                error.context["fallback_value"] = fallback_value
                return "partial"
            except Exception:
                return "failed"
        return "failed"
    
    def register_default(self, key: str, provider: Callable[[], Any]) -> None:
        """Register a default value provider for a fallback scenario."""
        self.default_providers[key] = provider
    
    def reset(self) -> None:
        pass
```

### GracefulDegradation

Disables non-critical features while keeping the core system operational.

```python
class GracefulDegradation(RecoveryStrategy):
    """
    Feature-level graceful degradation.
    Disables specific features/modules when they fail, without crashing the system.
    Suitable for: optional features (embeddings, semantic discovery, context building).
    """
    name: str = "graceful_degradation"
    priority: int = 40
    
    degraded_features: dict[str, bool] = {}  # feature_name → enabled
    
    def can_handle(self, error: ErrorRecord, policy: RecoveryPolicy) -> bool:
        return error.severity in (ErrorSeverity.RECOVERABLE, ErrorSeverity.WARNING)
    
    def execute(self, error: ErrorRecord, policy: RecoveryPolicy) -> str:
        feature = error.context.get("feature_name")
        if feature and feature in self.degraded_features:
            self.degraded_features[feature] = False
            return "partial"
        return "failed"
    
    def is_feature_enabled(self, feature: str) -> bool:
        return self.degraded_features.get(feature, True)
    
    def enabled_features(self) -> list[str]:
        return [f for f, enabled in self.degraded_features.items() if enabled]
    
    def degraded_features_list(self) -> list[str]:
        return [f for f, enabled in self.degraded_features.items() if not enabled]
    
    def reset(self) -> None:
        for feature in self.degraded_features:
            self.degraded_features[feature] = True
```

<!-- End of section: Concrete Recovery Strategies -->
