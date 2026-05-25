<!-- Derived from: error_handling_recovery.md -->
# Error Handling & Recovery — Standalone Usage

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

<!-- End of section: Standalone Usage -->
