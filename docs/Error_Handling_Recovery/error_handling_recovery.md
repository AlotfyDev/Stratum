# Error Handling & Recovery

Errors in a file system layered graph come from **multiple sources** (filesystem, network, memory, model, config) and at **multiple severity levels**. Rather than ad-hoc try/except blocks scattered through the codebase, the system defines a **unified error taxonomy** with **typed recovery strategies** and a **structured recovery pipeline**.

The Error Handling system is built on:
1. **Enum-based Taxonomy** — severity, category, source, fail-mode
2. **Abstract RecoveryStrategy** — template for all recovery logic
3. **Concrete Strategies** — retry, circuit breaker, fallback, graceful degradation
4. **RecoveryPipeline** — detect → classify → select → execute → verify → log
5. **State Recovery** — corruption detection, auto-repair, snapshot rollback, partial scan recovery
6. **Error Registry** — central tracking of errors, recovery attempts, and outcomes
7. **Edge Case Handlers** — per-scenario concrete strategies for known failure modes

## Enums

```python
class ErrorSeverity(str, Enum):
    CRITICAL    = "critical"      # System cannot proceed; immediate intervention required
    FATAL       = "fatal"         # Non-recoverable; process must terminate
    RECOVERABLE = "recoverable"   # Can be auto-recovered with a strategy
    WARNING     = "warning"       # Non-critical; logged and reported
    INFO        = "info"          # Informational; diagnostic tracking only


class ErrorCategory(str, Enum):
    SCAN        = "scan"          # Errors during directory traversal / file discovery
    PERSISTENCE = "persistence"   # Errors during save/load/delete from storage
    CACHE       = "cache"         # Errors during cache get/set/invalidation
    PIPELINE    = "pipeline"      # Errors during pipeline stage execution
    QUERY       = "query"         # Errors during query parsing, resolution, or execution
    DISCOVERY   = "discovery"     # Errors during semantic discovery or relation building


class ErrorSource(str, Enum):
    FILESYSTEM = "filesystem"     # Permission denied, broken symlink, disk full, I/O error
    NETWORK    = "network"        # Connection timeout, DNS failure, API unavailable
    MEMORY     = "memory"         # Out of memory, buffer overflow, streaming limit
    MODEL      = "model"          # Embedding model unavailable, encoding failure
    CONFIG     = "config"         # Invalid configuration, missing required setting


class FailMode(str, Enum):
    FAIL_FAST = "fail_fast"       # Abort immediately on error; surface to caller
    FAIL_SAFE = "fail_safe"       # Degrade gracefully; continue with fallback
```

## Error Record

```python
class ErrorRecord(VersionedMixin):
    """
    Individual error occurrence with full tracking metadata.
    Immutable once created; recovery outcomes recorded separately.
    """
    id: UUID
    severity: ErrorSeverity
    category: ErrorCategory
    source: ErrorSource
    timestamp: datetime
    message: str
    pipeline_name: Optional[str] = None
    stage_name: Optional[str] = None
    context: dict[str, Any] = {}          # Arbitrary key-value context
    exception_type: Optional[str] = None  # Fully-qualified exception class name
    stack_trace: Optional[str] = None
    recovery_attempted: bool = False
    recovery_strategy: Optional[str] = None
    recovery_outcome: Optional[str] = None  # "success", "failed", "partial"
    recovered: bool = False
    retry_count: int = 0
    checksum: Optional[str] = None        # For corruption detection
```

## Abstract Error Registry

```python
class ErrorRegistry:
    """
    Central registry for all error tracking, recovery attempts, and outcomes.
    Designed to be injected into pipelines, strategies, and state recovery managers.
    """
    def __init__(self):
        self._records: dict[UUID, ErrorRecord] = {}
        self._category_index: dict[ErrorCategory, list[UUID]] = {}
        self._severity_index: dict[ErrorSeverity, list[UUID]] = {}
        self._pipeline_index: dict[str, list[UUID]] = {}
    
    def record(self, error: ErrorRecord) -> None:
        """Record a new error."""
    
    def get(self, error_id: UUID) -> Optional[ErrorRecord]:
        """Retrieve an error record by ID."""
    
    def mark_recovered(self, error_id: UUID, strategy: str, outcome: str) -> None:
        """Mark an error as recovered with outcome details."""
    
    def get_by_category(self, category: ErrorCategory) -> list[ErrorRecord]:
        """Get all errors in a category."""
    
    def get_by_severity(self, severity: ErrorSeverity) -> list[ErrorRecord]:
        """Get all errors at a severity level."""
    
    def get_by_pipeline(self, pipeline_name: str) -> list[ErrorRecord]:
        """Get all errors for a pipeline."""
    
    def get_unrecovered(self) -> list[ErrorRecord]:
        """Get all errors that have not been recovered."""
    
    def recovery_rate(self) -> float:
        """Compute the recovery success rate."""
    
    def summary(self) -> dict[str, Any]:
        """Generate a summary report of all tracked errors."""
```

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

## Abstract Recovery Strategy (Template)

```python
class RecoveryStrategy:
    """
    Abstract template for all recovery strategies.
    Each concrete strategy implements a specific recovery pattern.
    """
    name: str = ""
    enabled: bool = True
    priority: int = 0  # Lower number = higher priority
    
    @abstractmethod
    def can_handle(self, error: ErrorRecord, policy: RecoveryPolicy) -> bool:
        """Determine if this strategy can handle the given error."""
        ...
    
    @abstractmethod
    def execute(self, error: ErrorRecord, policy: RecoveryPolicy) -> str:
        """
        Execute the recovery strategy.
        Returns: "success", "failed", or "partial".
        """
        ...
    
    @abstractmethod
    def reset(self) -> None:
        """Reset internal state (e.g., circuit breaker state)."""
        ...
    
    def get_metadata(self) -> dict[str, Any]:
        return {"name": self.name, "enabled": self.enabled, "priority": self.priority}
```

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

## State Recovery

State recovery handles **corruption, inconsistency, and partial failure** scenarios that affect the registry itself.

### Corruption Detection

```python
class CorruptionDetector:
    """
    Detects corruption in persisted state by:
    1. Checksum verification — compare stored hash against recomputed hash
    2. Structural validation — verify schema, required fields, referential integrity
    3. Boundary checks — detect truncated files, invalid byte lengths
    """
    def __init__(self, registry: ErrorRegistry):
        self.registry = registry
        self.checksum_algo: str = "sha256"
    
    def verify_node_integrity(self, node: FileSystemNode) -> bool:
        """Verify a single node's structural integrity."""
        stored_checksum = node.metadata.get("_checksum")
        if stored_checksum:
            computed = self._compute_node_checksum(node)
            return computed == stored_checksum
        return True
    
    def verify_registry_integrity(self, registry: dict[str, Any]) -> list[str]:
        """Full registry integrity check. Returns list of corruption descriptions."""
        issues: list[str] = []
        # Schema validation
        if "nodes" not in registry:
            issues.append("Missing 'nodes' key")
        if "layers" not in registry:
            issues.append("Missing 'layers' key")
        # Referential integrity
        node_ids = set(registry.get("nodes", {}).keys())
        for nid, node in registry.get("nodes", {}).items():
            if node.get("parent_id") and node["parent_id"] not in node_ids:
                issues.append(f"Node {nid}: orphan parent_id={node['parent_id']}")
        # Checksum validation
        stored_checksum = registry.get("_checksum")
        if stored_checksum:
            computed = self._compute_registry_checksum(registry)
            if computed != stored_checksum:
                issues.append("Registry checksum mismatch: data may be corrupted")
        return issues
    
    def detect_truncation(self, data: bytes, expected_length: int) -> bool:
        """Detect if a serialized blob was truncated."""
        return len(data) < expected_length
    
    def _compute_node_checksum(self, node: FileSystemNode) -> str:
        ...
    
    def _compute_registry_checksum(self, registry: dict[str, Any]) -> str:
        ...
```

### Auto-Repair Strategies

```python
class AutoRepairManager:
    """
    Auto-repair strategies triggered when corruption is detected.
    Attempts least-destructive repair first, escalating as needed.
    """
    def __init__(self, registry: ErrorRegistry):
        self.registry = registry
    
    def rebuild_index(self, registry: FileSystemRegistry) -> bool:
        """Rebuild all in-memory indices from raw node data."""
        ...
    
    def reload_from_disk(self, adapter: PersistenceAdapter) -> Optional[FileSystemRegistry]:
        """Reload the entire registry from the persistence backend."""
        ...
    
    def recompute_hash(self, node: FileSystemNode) -> str:
        """Recompute content hash for a specific node."""
        ...
    
    def rollback_to_checkpoint(self, checkpoint_id: str, adapter: PersistenceAdapter) -> bool:
        """Roll back registry to a previous known-good checkpoint."""
        ...
    
    def repair_corrupted_file(self, file_path: str) -> bool:
        """Attempt to repair a corrupted persistence file (auto-rename, recreate)."""
        ...
```

### Snapshot Rollback

```python
class SnapshotRollback:
    """
    Checkpoint-based rollback for state recovery.
    PersistenceSyncPipeline creates checkpoints; this component restores from them.
    """
    checkpoint_dir: str = ""
    
    def create_checkpoint(self, registry: dict[str, Any]) -> str:
        """Create a named checkpoint of the current registry state."""
        checkpoint_id = f"ckpt_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}_{uuid4().hex[:8]}"
        path = Path(self.checkpoint_dir) / f"{checkpoint_id}.json"
        data = {
            "id": checkpoint_id,
            "timestamp": datetime.utcnow().isoformat(),
            "registry": registry,
            "checksum": self._compute_checksum(registry),
        }
        path.write_text(json.dumps(data, default=str))
        return checkpoint_id
    
    def restore_from_checkpoint(self, checkpoint_id: str) -> Optional[dict[str, Any]]:
        """Restore registry state from a checkpoint."""
        path = Path(self.checkpoint_dir) / f"{checkpoint_id}.json"
        if not path.exists():
            return None
        data = json.loads(path.read_text())
        stored_checksum = data.get("checksum")
        computed = self._compute_checksum(data["registry"])
        if stored_checksum and computed != stored_checksum:
            return None  # Checkpoint itself is corrupted
        return data["registry"]
    
    def list_checkpoints(self) -> list[dict[str, str]]:
        """List all available checkpoints with timestamps."""
        ...
    
    def _compute_checksum(self, data: dict) -> str:
        return hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()
```

### Partial Scan Recovery

```python
class PartialScanRecovery:
    """
    Saves scan progress and allows resumption from the last checkpoint.
    Critical for large directory trees where a single scan may take significant time.
    """
    progress_file: str = ""
    
    def save_progress(self, scanned_paths: set[str], pending_paths: set[str],
                      registry_snapshot: dict[str, Any]) -> None:
        """Save current scan progress to a recovery file."""
        progress = {
            "timestamp": datetime.utcnow().isoformat(),
            "scanned": list(scanned_paths),
            "pending": list(pending_paths),
            "registry": registry_snapshot,
        }
        Path(self.progress_file).write_text(json.dumps(progress, default=str))
    
    def load_progress(self) -> Optional[dict[str, Any]]:
        """Load saved scan progress. Returns None if no progress file exists."""
        path = Path(self.progress_file)
        if not path.exists():
            return None
        return json.loads(path.read_text())
    
    def resume_from_checkpoint(self, scan_pipeline: ScanPipeline) -> bool:
        """Resume a previously interrupted scan from the last checkpoint."""
        progress = self.load_progress()
        if not progress:
            return False
        pending = set(progress["pending"])
        scanned = set(progress["scanned"])
        if not pending:
            return False
        # Rebuild the scan pipeline state and continue
        ...
        return True
    
    def clear_progress(self) -> None:
        """Clear the progress file after successful completion."""
        path = Path(self.progress_file)
        if path.exists():
            path.unlink()
```

## Edge Case Handlers

Each edge case is handled by a concrete strategy that implements `RecoveryStrategy` and is registered in the `RecoveryPipeline`.

### Permission Denied During Scan

```python
class PermissionDeniedHandler(RecoveryStrategy):
    """
    Permission denied during scan: skip inaccessible paths, continue scan,
    report summary of skipped paths at the end.
    """
    name: str = "permission_denied"
    priority: int = 20
    skipped_paths: list[str] = []
    
    def can_handle(self, error: ErrorRecord, policy: RecoveryPolicy) -> bool:
        return (error.category == ErrorCategory.SCAN and
                error.source == ErrorSource.FILESYSTEM and
                "Permission denied" in error.message)
    
    def execute(self, error: ErrorRecord, policy: RecoveryPolicy) -> str:
        path = error.context.get("path", "unknown")
        self.skipped_paths.append(path)
        logger.warning(f"Skipping inaccessible path: {path}")
        return "partial"
    
    def report_summary(self) -> dict[str, Any]:
        return {
            "skipped_count": len(self.skipped_paths),
            "skipped_paths": self.skipped_paths,
        }
    
    def reset(self) -> None:
        self.skipped_paths.clear()
```

### Broken Symlinks

```python
class BrokenSymlinkHandler(RecoveryStrategy):
    """
    Broken symlinks: detect via os.path.exists() or os.lstat(), skip, and log.
    """
    name: str = "broken_symlink"
    priority: int = 20
    broken_symlinks: list[str] = []
    
    def can_handle(self, error: ErrorRecord, policy: RecoveryPolicy) -> bool:
        return (error.category == ErrorCategory.SCAN and
                error.source == ErrorSource.FILESYSTEM and
                ("broken symlink" in error.message.lower() or
                 "no such file" in error.message.lower()))
    
    def execute(self, error: ErrorRecord, policy: RecoveryPolicy) -> str:
        path = error.context.get("path", "unknown")
        self.broken_symlinks.append(path)
        logger.debug(f"Skipping broken symlink: {path}")
        return "partial"
    
    def reset(self) -> None:
        self.broken_symlinks.clear()
```

### Corrupted Persistence Files

```python
class CorruptedPersistenceHandler(RecoveryStrategy):
    """
    Corrupted persistence files: detect invalid format/checksum,
    auto-rename the corrupted file, recreate from scratch or last checkpoint.
    """
    name: str = "corrupted_persistence"
    priority: int = 10
    
    def can_handle(self, error: ErrorRecord, policy: RecoveryPolicy) -> bool:
        return (error.category == ErrorCategory.PERSISTENCE and
                ("corrupted" in error.message.lower() or
                 "checksum" in error.message.lower() or
                 "parse error" in error.message.lower()))
    
    def execute(self, error: ErrorRecord, policy: RecoveryPolicy) -> str:
        file_path = error.context.get("file_path", "")
        if file_path and Path(file_path).exists():
            backup_path = file_path + f".corrupted.{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}"
            Path(file_path).rename(backup_path)
            logger.info(f"Renamed corrupted file: {file_path} → {backup_path}")
        return "partial"
    
    def reset(self) -> None:
        pass
```

### Embedding Model Unavailable

```python
class EmbeddingModelUnavailableHandler(RecoveryStrategy):
    """
    Embedding model unavailable: skip embedding generation for this batch,
    log the failure, continue pipeline without embeddings (graceful skip).
    """
    name: str = "embedding_unavailable"
    priority: int = 30
    
    def can_handle(self, error: ErrorRecord, policy: RecoveryPolicy) -> bool:
        return (error.category in (ErrorCategory.PIPELINE, ErrorCategory.QUERY) and
                error.source == ErrorSource.MODEL and
                "embedding" in error.message.lower())
    
    def execute(self, error: ErrorRecord, policy: RecoveryPolicy) -> str:
        logger.warning("Embedding model unavailable; continuing without embeddings")
        error.context["embeddings_skipped"] = True
        return "partial"
    
    def reset(self) -> None:
        pass
```

### Memory Limit During Large File Scan

```python
class MemoryLimitHandler(RecoveryStrategy):
    """
    Memory limit during large file scan: stream the file instead of loading
    entirely into memory. If still exceeds threshold, skip the file.
    """
    name: str = "memory_limit"
    priority: int = 20
    max_file_bytes: int = 500 * 1024 * 1024  # 500 MB
    
    def can_handle(self, error: ErrorRecord, policy: RecoveryPolicy) -> bool:
        return (error.category == ErrorCategory.SCAN and
                error.source == ErrorSource.MEMORY)
    
    def execute(self, error: ErrorRecord, policy: RecoveryPolicy) -> str:
        file_size = error.context.get("file_size", 0)
        if file_size > self.max_file_bytes:
            logger.info(f"Skipping file exceeding memory threshold: {file_size} bytes")
            return "partial"
        # Fall back to streaming mode
        error.context["streaming_mode"] = True
        return "partial"
    
    def reset(self) -> None:
        pass
```

### Concurrent Access Conflicts

```python
class ConcurrentAccessHandler(RecoveryStrategy):
    """
    Concurrent access conflicts: lock timeout, retry with backoff,
    abort if unable to acquire lock after configured attempts.
    """
    name: str = "concurrent_access"
    priority: int = 10
    max_lock_retries: int = 3
    
    def can_handle(self, error: ErrorRecord, policy: RecoveryPolicy) -> bool:
        return ("lock" in error.message.lower() or
                "timeout" in error.message.lower() or
                "concurrent" in error.message.lower())
    
    def execute(self, error: ErrorRecord, policy: RecoveryPolicy) -> str:
        for attempt in range(self.max_lock_retries):
            delay = 0.5 * (2 ** attempt)
            time.sleep(delay)
            try:
                # Retry lock acquisition
                acquired = self._retry_lock(error)
                if acquired:
                    return "success"
            except Exception:
                continue
        logger.error("Max lock retries exceeded; aborting")
        return "failed"
    
    def _retry_lock(self, error: ErrorRecord) -> bool:
        ...
    
    def reset(self) -> None:
        pass
```

### Recursive Symlink Loops

```python
class RecursiveSymlinkHandler(RecoveryStrategy):
    """
    Recursive symlink loops: track visited inodes, enforce maximum depth,
    detect cycles by path comparison.
    """
    name: str = "recursive_symlink"
    priority: int = 20
    max_depth: int = 40
    _visited_inodes: set[int] = set()
    
    def can_handle(self, error: ErrorRecord, policy: RecoveryPolicy) -> bool:
        return (error.category == ErrorCategory.SCAN and
                error.source == ErrorSource.FILESYSTEM and
                ("symlink" in error.message.lower() or
                 "recursion" in error.message.lower() or
                 "max depth" in error.message.lower()))
    
    def execute(self, error: ErrorRecord, policy: RecoveryPolicy) -> str:
        inode = error.context.get("inode", 0)
        path = error.context.get("path", "")
        if inode:
            self._visited_inodes.add(inode)
        logger.debug(f"Detected symlink loop at depth {error.context.get('depth', '?')}: {path}")
        return "partial"
    
    def reset(self) -> None:
        self._visited_inodes.clear()
```

## Standalone Usage

Error handling components are designed to work **independently** of the rest of the system:

```python
# Standalone error tracking
registry = ErrorRegistry()
record = ErrorRecord(
    id=uuid4(),
    severity=ErrorSeverity.RECOVERABLE,
    category=ErrorCategory.SCAN,
    source=ErrorSource.FILESYSTEM,
    timestamp=datetime.utcnow(),
    message="Permission denied: /system/restricted",
)
registry.record(record)

# Standalone recovery pipeline
policy = RecoveryPolicy(pipeline_name="scan", max_retries=2)
retry = RetryStrategy(max_retries=2, base_delay=0.5)
pipeline = RecoveryPipeline(registry=registry, strategies=[retry])
pipeline.handle(record, policy)

# Standalone state recovery
detector = CorruptionDetector(registry)
issues = detector.verify_registry_integrity({"nodes": {}})
print(f"Corruption issues: {issues}")

# Standalone checkpoint/rollback
rollback = SnapshotRollback(checkpoint_dir="./checkpoints")
ckpt_id = rollback.create_checkpoint(registry_state)
restored = rollback.restore_from_checkpoint(ckpt_id)
```
