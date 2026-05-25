# Mutation Pipeline

Handles state-changing operations on the registry.

## Pipeline Definition

```
validate_mutation → check_state_transition → [acquire_lock] → execute_mutation
→ cascade_update → bump_versions → invalidate_caches → audit_log
→ [release_lock] → [persist_change]
```

## Stage Contracts

| Stage | Contract | Input | Output |
|-------|----------|-------|--------|
| `ValidateMutation` | Validate mutation is legal | `mutation_request` | `is_valid: bool` |
| `CheckStateTransition` | Verify state machine allows transition | `current_state`, `target_state` | `is_valid: bool` |
| `AcquireLock` (optional) | Acquire lock for concurrent safety | `target_ids` | `lock: LockHandle` |
| `ExecuteMutation` | Perform the mutation | `mutation_request`, `registry` | `registry` (modified) |
| `CascadeUpdate` | Propagate effects to children/relations | `mutation_result` | `cascade_result` |
| `BumpVersions` | Increment versions for all affected entities | `affected_ids` | — |
| `InvalidateCaches` | Invalidate all related caches | `affected_ids` | — |
| `AuditLog` | Record mutation in audit trail | `mutation_request`, `result` | — |
| `ReleaseLock` (optional) | Release acquired lock | `lock` | — |
| `PersistChange` (optional) | Save mutation to storage | `registry`, `affected_ids` | — |

## Pipeline Implementation

```python
class MutationPipeline(Pipeline):
    """
    Pipeline: mutation_request → validate → execute → cascade → persist
    """
    
    def build_stages(self,
                     executor: Stage,
                     cascader: Optional[Stage] = None,
                     persist_processor: Optional[Stage] = None,
                     lock_manager: Optional[Stage] = None,
                     **kwargs) -> list[Stage]:
        
        stages: list[Stage] = [
            ValidateMutation(),
            CheckStateTransition(),
        ]
        
        if lock_manager:
            stages.append(lock_manager.acquire_stage())
        
        stages.extend([
            executor,                  # Injected: DeleteExecutor / MoveExecutor / RenameExecutor / CopyExecutor
            cascader or CascadeUpdate(),
            BumpVersions(),
            InvalidateCaches(),
            AuditLog(),
        ])
        
        if lock_manager:
            stages.append(lock_manager.release_stage())
        
        if persist_processor:
            stages.append(persist_processor)
        
        return stages
```

## Injected Processing Units

| Executor | Operation | Description |
|----------|-----------|-------------|
| `DeleteExecutor` | Soft/hard delete | Mark node as DELETED, optionally purge |
| `MoveExecutor` | Move node | Update parent, depth, layer, path |
| `RenameExecutor` | Rename node | Update name, bump version |
| `CopyExecutor` | Copy node | Deep copy with new UUIDs |
| `RestoreExecutor` | Restore deleted | Reverse soft delete |

## Cascade Rules

| Mutation | Cascade Effect |
|----------|---------------|
| Delete folder | Children: cascade delete or orphan? |
| Rename folder | Children: update resolved `AbsolutePath` (via ASSOCIATED_WITH) |
| Move folder | Children: update `parent_id`, `depth`, `layer` |
| Delete node | Semantic relations: remove all referencing this node |
| Delete node | Contexts: remove from `participants` list |

## Data Flow

```
StageContext.data accumulation:
  1. ValidateMutation → {"mutation_request": ..., "is_valid": True}
  2. CheckStateTransition → {..., "transition_valid": True}
  3. AcquireLock → {..., "lock": LockHandle(...)}
  4. ExecuteMutation → {..., "mutation_result": {...}}
  5. CascadeUpdate → {..., "cascade_result": {"affected_ids": [UUID, ...]}}
  6. BumpVersions → (increments versions on affected entities)
  7. InvalidateCaches → (invalidates node/graph/embedding caches)
  8. AuditLog → (records mutation in audit trail)
  9. ReleaseLock → (releases lock)
  10. PersistChange → (saves to storage)
```
