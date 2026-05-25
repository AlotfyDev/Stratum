<!-- Derived from: error_handling_recovery.md -->
# Error Handling & Recovery — State Recovery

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

<!-- End of section: State Recovery -->
