<!-- Derived from: error_handling_recovery.md -->
# Error Handling & Recovery — Edge Case Handlers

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

<!-- End of section: Edge Case Handlers -->
