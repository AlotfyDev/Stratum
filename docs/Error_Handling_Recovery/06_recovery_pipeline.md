<!-- Derived from: error_handling_recovery.md -->
# Error Handling & Recovery — Recovery Pipeline

## Fail-Fast vs Fail-Safe Decision Matrix

| Condition | Fail-Fast | Fail-Safe |
|-----------|-----------|-----------|
| Error Severity | CRITICAL, FATAL | RECOVERABLE, WARNING, INFO |
| Data integrity risk | High (corruption possible) | Low (no data loss) |
| Recovery strategy available | No | Yes |
| Operation type | Write/Mutation | Read/Query/Scan |
| External dependency | Model unavailable → abort | Cache miss → empty result |
| Pipeline stage | Validation, Lock acquisition | Content loading, Formatting |
| Circuit breaker | State = OPEN | State = CLOSED |
| Configuration mismatch | Invalid config → crash | Missing config → use default |

## Recovery Pipeline

The `RecoveryPipeline` is itself a structured pipeline with sequential stages. Every error flows through this pipeline before any recovery action is taken.

```python
class RecoveryPipeline(Pipeline):
    """
    Structured pipeline for error handling and recovery.
    
    Lifecycle:
        detect_error → classify → select_strategy → execute_recovery → verify → log
    """
    registry: ErrorRegistry
    strategies: list[RecoveryStrategy]
    
    def build_stages(self) -> list[Stage]:
        return [
            DetectError(registry=self.registry),
            ClassifyError(registry=self.registry),
            SelectStrategy(strategies=self.strategies),
            ExecuteRecovery(registry=self.registry),
            VerifyRecovery(registry=self.registry),
            LogRecovery(registry=self.registry),
        ]
    
    def handle(self, error: ErrorRecord, policy: RecoveryPolicy) -> bool:
        """Convenience method to run the full pipeline for a single error."""
        context = StageContext(pipeline_id=self.name)
        context.data["error"] = error
        context.data["policy"] = policy
        result = self.execute(context)
        return error.recovered if result.outcome == StageOutcome.CONTINUE else False
```

### Stage: DetectError

```python
class DetectError(Stage):
    """
    Detect and capture the error with full context.
    Wraps raw exceptions into structured ErrorRecord.
    """
    def execute(self, context: StageContext) -> StageResult:
        exception = context.data.get("exception")
        raw_error = context.data.get("raw_error")
        
        if exception:
            record = ErrorRecord(
                id=uuid4(),
                severity=self._infer_severity(exception),
                category=self._infer_category(exception),
                source=self._infer_source(exception),
                timestamp=datetime.utcnow(),
                message=str(exception),
                pipeline_name=context.data.get("pipeline_name"),
                stage_name=context.data.get("stage_name"),
                exception_type=type(exception).__name__,
            )
        elif raw_error:
            record = ErrorRecord(**raw_error)
        else:
            return StageResult(outcome=StageOutcome.SKIP, message="No error to detect")
        
        self.registry.record(record)
        context.data["error_record"] = record
        return StageResult(outcome=StageOutcome.CONTINUE, data={"record": record})
    
    def _infer_severity(self, exc: Exception) -> ErrorSeverity:
        # Mapping from exception types to severity levels
        ...
    
    def _infer_category(self, exc: Exception) -> ErrorCategory:
        ...
    
    def _infer_source(self, exc: Exception) -> ErrorSource:
        ...
```

### Stage: ClassifyError

```python
class ClassifyError(Stage):
    """
    Classify the error against the active RecoveryPolicy.
    Determines if recovery should be attempted, and what fail-mode applies.
    """
    def execute(self, context: StageContext) -> StageResult:
        record: ErrorRecord = context.data.get("error_record")
        policy: RecoveryPolicy = context.data.get("policy")
        
        if not record or not policy:
            return StageResult(outcome=StageOutcome.ABORT, message="Missing record or policy")
        
        # Check if this error category/source is excluded
        if record.category in policy.excluded_categories:
            return StageResult(outcome=StageOutcome.SKIP, message="Category excluded from recovery")
        if record.source in policy.excluded_sources:
            return StageResult(outcome=StageOutcome.SKIP, message="Source excluded from recovery")
        
        # Determine fail mode
        if record.severity in (ErrorSeverity.CRITICAL, ErrorSeverity.FATAL):
            context.data["effective_fail_mode"] = FailMode.FAIL_FAST
        elif policy.fail_mode == FailMode.FAIL_FAST:
            context.data["effective_fail_mode"] = FailMode.FAIL_FAST
        else:
            context.data["effective_fail_mode"] = FailMode.FAIL_SAFE
        
        return StageResult(outcome=StageOutcome.CONTINUE, data={"record": record, "policy": policy})
```

### Stage: SelectStrategy

```python
class SelectStrategy(Stage):
    """
    Select the best recovery strategy based on the error and policy.
    Strategies are tried in priority order.
    """
    def __init__(self, strategies: list[RecoveryStrategy]):
        super().__init__()
        self.strategies = sorted(strategies, key=lambda s: s.priority)
    
    def execute(self, context: StageContext) -> StageResult:
        record: ErrorRecord = context.data.get("error_record")
        policy: RecoveryPolicy = context.data.get("policy")
        fail_mode: FailMode = context.data.get("effective_fail_mode")
        
        if fail_mode == FailMode.FAIL_FAST:
            return StageResult(outcome=StageOutcome.ABORT, message=fail_mode.value)
        
        for strategy in self.strategies:
            if strategy.enabled and strategy.can_handle(record, policy):
                context.data["selected_strategy"] = strategy
                return StageResult(outcome=StageOutcome.CONTINUE, data={"strategy": strategy.name})
        
        return StageResult(outcome=StageOutcome.SKIP, message="No applicable strategy")
```

### Stage: ExecuteRecovery

```python
class ExecuteRecovery(Stage):
    """
    Execute the selected recovery strategy.
    Records the attempt and outcome on the ErrorRecord.
    """
    def execute(self, context: StageContext) -> StageResult:
        record: ErrorRecord = context.data.get("error_record")
        strategy: RecoveryStrategy = context.data.get("selected_strategy")
        
        if not strategy:
            return StageResult(outcome=StageOutcome.SKIP, message="No strategy to execute")
        
        record.recovery_attempted = True
        record.recovery_strategy = strategy.name
        outcome = strategy.execute(record, context.data.get("policy"))
        record.recovery_outcome = outcome
        
        if outcome == "success":
            record.recovered = True
            return StageResult(outcome=StageOutcome.CONTINUE, message=f"Recovered via {strategy.name}")
        elif outcome == "partial":
            record.recovered = True
            return StageResult(outcome=StageOutcome.CONTINUE, message=f"Partial recovery via {strategy.name}")
        else:
            record.recovered = False
            return StageResult(outcome=StageOutcome.CONTINUE, message=f"Recovery failed via {strategy.name}")
```

### Stage: VerifyRecovery

```python
class VerifyRecovery(Stage):
    """
    Verify that the recovery was successful.
    Re-runs validation checks or status probes.
    """
    def execute(self, context: StageContext) -> StageResult:
        record: ErrorRecord = context.data.get("error_record")
        
        if not record.recovered:
            return StageResult(outcome=StageOutcome.CONTINUE, message="Not recovered; no verification needed")
        
        try:
            verified = self._verify(record)
            if not verified:
                record.recovered = False
                record.recovery_outcome = "failed"
                return StageResult(outcome=StageOutcome.CONTINUE, message="Verification failed")
            return StageResult(outcome=StageOutcome.CONTINUE, message="Verification passed")
        except Exception as e:
            record.recovered = False
            record.recovery_outcome = "failed"
            return StageResult(outcome=StageOutcome.CONTINUE, message=f"Verification error: {e}")
    
    def _verify(self, record: ErrorRecord) -> bool:
        """
        Verification logic varies by category:
        - PERSISTENCE: checksum check, read-back validation
        - CACHE: re-read from cache, compare values
        - FILESYSTEM: stat check, re-scan
        """
        ...
```

### Stage: LogRecovery

```python
class LogRecovery(Stage):
    """
    Final stage — log the recovery attempt, outcome, and any remaining errors.
    Updates the ErrorRegistry and writes to diagnostic log.
    """
    def execute(self, context: StageContext) -> StageResult:
        record: ErrorRecord = context.data.get("error_record")
        self.registry.mark_recovered(
            record.id,
            record.recovery_strategy or "none",
            record.recovery_outcome or "not_attempted",
        )
        
        if record.recovered:
            logger.info(f"Recovered [{record.id}]: {record.message}")
        elif record.recovery_attempted:
            logger.warning(f"Recovery failed [{record.id}]: {record.message}")
        else:
            logger.error(f"Unhandled error [{record.id}]: {record.message}")
        
        return StageResult(outcome=StageOutcome.CONTINUE, data={"registry": self.registry})
```

<!-- End of section: Recovery Pipeline -->
