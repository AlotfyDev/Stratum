<!-- Derived from: error_handling_recovery.md -->
# Error Handling & Recovery — Error Registry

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

<!-- End of section: Error Registry -->
