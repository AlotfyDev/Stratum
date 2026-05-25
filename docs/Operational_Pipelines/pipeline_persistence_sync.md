# Persistence Sync Pipeline

Handles synchronization between in-memory registry and persistent storage.

## Pipeline Definition

```
detect_dirty → acquire_save_lock → prepare_save_batch → write_to_storage
→ verify_integrity → update_last_saved_marker → release_save_lock → [compact_storage]
```

## Stage Contracts

| Stage | Contract | Input | Output |
|-------|----------|-------|--------|
| `DetectDirtyEntities` | Find entities changed since last save | `registry` | `dirty_ids: dict[str, list[UUID]]` |
| `AcquireSaveLock` | Prevent concurrent writes | — | `lock: LockHandle` |
| `PrepareSaveBatch` | Group dirty entities by type for batch save | `dirty_ids`, `registry` | `batch: SaveBatch` |
| `WriteToStorage` | Execute batch write via adapter | `batch`, `adapter` | — |
| `VerifyIntegrity` | Verify saved data is consistent | `batch` | `is_valid: bool` |
| `UpdateLastSavedMarker` | Update checkpoint timestamp | — | — |
| `ReleaseSaveLock` | Release write lock | `lock` | — |
| `CompactStorage` (optional) | Clean up deleted entities, merge small files | — | — |

## Pipeline Implementation

```python
class PersistenceSyncPipeline(Pipeline):
    """
    Pipeline: registry → detect_dirty → batch → write → verify → checkpoint
    """
    
    def build_stages(self,
                     storage_adapter: Stage,
                     compactor: Optional[Stage] = None,
                     **kwargs) -> list[Stage]:
        
        stages: list[Stage] = [
            DetectDirtyEntities(),
            AcquireSaveLock(),
            PrepareSaveBatch(),
            storage_adapter,           # Injected: DiskWrite / GraphWrite / RelationalWrite
            VerifyIntegrity(),
            UpdateLastSavedMarker(),
            ReleaseSaveLock(),
        ]
        
        if compactor:
            stages.append(compactor)   # Injected: DiskCompactor / NoCompactor
        
        return stages
```

## Injected Processing Units

| Stage | Units |
|-------|-------|
| WriteToStorage | `DiskWriteProcessor`, `GraphWriteProcessor`, `RelationalWriteProcessor` |
| CompactStorage | `DiskCompactor`, `NoCompactor` |

## Dirty Tracking Strategy

- Each entity tracks `version` — changed if `version > last_saved_version`
- Registry maintains `last_saved_at` timestamp
- Entities modified after `last_saved_at` are dirty
- On successful save: update `last_saved_version` for all saved entities

## Atomic Save Strategy

1. Write to temporary file/location
2. Verify integrity of written data
3. Atomic rename/move to final location
4. Update checkpoint marker

## Data Flow

```
StageContext.data accumulation:
  1. DetectDirtyEntities → {"dirty_ids": {"nodes": [UUID], "layers": [int], ...}}
  2. AcquireSaveLock → {..., "lock": LockHandle(...)}
  3. PrepareSaveBatch → {..., "batch": SaveBatch(nodes=[], layers=[], relations=[], ...)}
  4. WriteToStorage → (writes batch to storage via adapter)
  5. VerifyIntegrity → {..., "integrity_check": True}
  6. UpdateLastSavedMarker → (updates checkpoint timestamp)
  7. ReleaseSaveLock → (releases lock)
  8. CompactStorage → (cleans up deleted entities, merges files)
```
