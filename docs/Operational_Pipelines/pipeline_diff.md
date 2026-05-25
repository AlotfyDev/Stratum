# Diff Pipeline

Compares current filesystem state against persisted registry to detect changes.

## Pipeline Definition

```
load_persisted → rescan → build_index_maps → detect_creates → detect_deletes
→ detect_renames → detect_moves → detect_content_changes → mark_unchanged
→ apply_diff → invalidate_caches → [persist]
```

## Stage Contracts

| Stage | Contract | Input | Output |
|-------|----------|-------|--------|
| `LoadPersistedRegistry` | Load previous state from disk | `storage_path` | `previous_registry: FileSystemRegistry` |
| `RescanFilesystem` | Quick scan to get current file listing | `starting_point` | `current_entries: list[FileSystemEntry]` |
| `BuildIndexMaps` | Create lookup maps for both states | `previous_registry`, `current_entries` | `prev_index`, `curr_index` |
| `DetectCreates` | Find entries not in previous state | `prev_index`, `curr_index` | `created: list[FileSystemEntry]` |
| `DetectDeletes` | Find persisted nodes not on disk | `prev_index`, `curr_index` | `deleted: list[UUID]` |
| `DetectRenames` | Same parent, same hash, different name | `prev_index`, `curr_index` | `renamed: list[RenamePair]` |
| `DetectMoves` | Same hash, different parent path | `prev_index`, `curr_index` | `moved: list[MovePair]` |
| `DetectContentChanges` | Same path, different content_hash | `prev_index`, `curr_index` | `modified: list[UUID]` |
| `MarkUnchanged` | Everything else | `all_detected` | `unchanged: list[UUID]` |
| `ApplyDiffToRegistry` | Update registry with detected changes | `registry`, `diff_result` | `registry` (updated) |
| `InvalidateCaches` | Invalidate caches for changed nodes | `diff_result` | — |

## Pipeline Implementation

```python
class DiffPipeline(Pipeline):
    """
    Pipeline: persisted_state + current_fs → diff_result → updated_registry
    """
    
    def build_stages(self,
                     load_processor: Stage,
                     rescan_processor: Stage,
                     persist_processor: Optional[Stage] = None,
                     **kwargs) -> list[Stage]:
        
        return [
            load_processor,             # Injected: DiskLoad / NoLoad (first run)
            rescan_processor,           # Injected: QuickScanProcessor
            BuildIndexMaps(),
            DetectCreates(),
            DetectDeletes(),
            DetectRenames(),
            DetectMoves(),
            DetectContentChanges(),
            MarkUnchanged(),
            ApplyDiffToRegistry(),
            InvalidateCaches(),
            persist_processor or NoPersist(),
        ]
```

## Injected Processing Units

| Stage | Default Unit | Alternative Units |
|-------|-------------|-------------------|
| LoadPersistedRegistry | `NoLoadProcessor` (first run) | `DiskLoadProcessor` |
| RescanFilesystem | `QuickScanProcessor` | `FullScanProcessor` |
| PersistRegistry | `NoPersistProcessor` | `DiskPersistProcessor` |

## Detection Algorithms

### DetectCreates
- Compare `curr_index` (current filesystem entries) against `prev_index` (persisted node paths)
- Entry path not found in `prev_index` → `CREATED` state

### DetectDeletes
- Compare `prev_index` against `curr_index`
- Persisted node path not found in `curr_index` → `DELETED` state

### DetectRenames
- Group entries by parent directory
- Within same parent: same `content_hash`, different `name` → `RENAMED` state
- Update node name, keep same UUID

### DetectMoves
- Same `content_hash` (or same node UUID), different parent path → `MOVED` state
- Update `parent_id`, `depth`, reassign to new layer; update linked `AbsolutePath` via ASSOCIATED_WITH

### DetectContentChanges
- Same path, different `content_hash` → `RECENTLY_UPDATED` state
- Trigger content reload and embedding invalidation

### MarkUnchanged
- Node exists in both indices, same path, same hash → `UNCHANGED` state

## Data Flow

```
StageContext.data accumulation:
  1. LoadPersistedRegistry → {"previous_registry": FileSystemRegistry(...)}
  2. RescanFilesystem → {..., "current_entries": [FileSystemEntry(...), ...]}
  3. BuildIndexMaps → {..., "prev_index": {path: UUID}, "curr_index": {path: entry}}
  4. DetectCreates → {..., "created": [entry, ...]}
  5. DetectDeletes → {..., "deleted": [UUID, ...]}
  6. DetectRenames → {..., "renamed": [RenamePair(from, to), ...]}
  7. DetectMoves → {..., "moved": [MovePair(from_path, to_path), ...]}
  8. DetectContentChanges → {..., "modified": [UUID, ...]}
  9. MarkUnchanged → {..., "unchanged": [UUID, ...]}
  10. ApplyDiffToRegistry → (updates registry with all detected changes)
  11. InvalidateCaches → (invalidates caches for affected nodes)
```
