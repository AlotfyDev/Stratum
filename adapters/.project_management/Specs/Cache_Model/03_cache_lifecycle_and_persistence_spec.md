# Cache Lifecycle and Persistence — Design Spec

## Refresh Strategies

Three strategies, ordered by increasing sophistication:

| Strategy | Speed | Freshness | Complexity | When to Use |
|----------|-------|-----------|------------|-------------|
| Full rebuild | Slow | Perfect | Low | First run, `mode="recreate"`, after schema change |
| Incremental | Fast | Near-perfect | Medium | Normal operation, `mode="incremental"` |
| Event-driven | Instant (deferred) | Perfect | High | Phase 2 (file watcher, inotify) |

---

## Strategy 1: Full Rebuild

### Trigger Conditions

- Pipeline invoked with `mode="recreate"`
- Cache checkpoint version != current software version
- Explicit API call: `cache_manager.clear(all=True)`
- Cache data corruption detected

### Execution

```
1. CacheManager.clear(all=True)
   ├── NodeCacheStore.clear()
   ├── HashCacheStore.clear()
   ├── EmbeddingCacheStore.clear()
   ├── NodeMetadataCacheStore.clear()
   ├── QueryCacheStore.clear()
   └── RunStateStore.clear()

2. For each cacheable store:
   ├── NodeCacheStore.seed_from_kuzu(graph)     # Re-read all taxonomy nodes (including PATH nodes)
   ├── NodeMetadataCacheStore.rebuild_from(NodeCacheStore)  # Rebuild indexes
   └── RunStateStore loads last run from disk

3. EmbeddingCacheStore: not rebuilt from Kuzu (vectors not queryable via Cypher).
   Loaded from checkpoint file if available, else left empty.

4. CacheManager writes fresh checkpoint.
```

### Cost

- NodeCacheStore: 1 Kuzu query (full scan), O(N) entries in memory
- NodeMetadataCacheStore: 1 Kuzu query, O(N) entries
- EmbeddingCacheStore: load from disk, O(N) vectors
- Total: ~100-500ms for 10K paths + 500 nodes

### Path Node Seeding

On first run (or full rebuild), `NodeCacheStore` seeds path-specific nodes from Kuzu:

```sql
MATCH (n:TaxonomyNode)-[:has_node_type]->(t:NodeType {name: 'path'})
RETURN n.uuid, n.name, n.absolute_path, n.relative_path, n.path_hash, n.id
```

Path nodes (Path, AbsolutePath, RelativePath) are stored in `NodeCacheStore` alongside all other TaxonomyNode instances. The `by_path` secondary index is populated during seeding to enable O(1) path-string lookups.

---

## Strategy 2: Incremental Refresh

### Trigger Conditions

- Pipeline invoked with `mode="incremental"`
- Normal scheduled runs

### Execution

```
CacheManager.refresh(categories=["nodes", "metadata"])

 NodeCacheStore:
    1. Query Kuzu for all taxonomy nodes modified since cache's last obs timestamp
       MATCH (n:TaxonomyNode)
       WHERE n.last_synced > $cache_timestamp
       RETURN n.*
    2. For each returned node:
      a. If known and unchanged → skip
      b. If known and changed → update entry
      c. If unknown → insert new entry
    3. Detect deletions: nodes in cache but not in Kuzu → remove from cache

 NodeMetadataCacheStore:
    1. Rebuild lightweight indexes from NodeCacheStore
       NodeMetadataCacheStore.rebuild_from(node_cache_store)

### Node Cache Refresh

After an incremental pipeline run completes, updated nodes replace stale entries in `NodeCacheStore`:

1. `TaxonomyGraphStorageStage` writes node changes to Kuzu
2. `CacheManager` detects the completion event
3. For each node written, upsert into `NodeCacheStore`
4. `NodeMetadataCacheStore.rebuild_from(NodeCacheStore)` refreshes lightweight indexes

This ensures the in-memory cache is consistent with Kuzu after each pipeline execution without requiring a full reseed.

 EmbeddingCacheStore:
   1. No incremental refresh from Kuzu (vectors are in FAISS, not queryable via Cypher)
   2. Only updated during embed operations (write-through)
```

### Staleness Detection

Each cache entry carries a `last_verified` timestamp. During incremental refresh:

| Entry State | Action |
|-------------|--------|
| `last_verified` > Kuzu's max modification time | Skip (definitely fresh) |
| `last_verified` < Kuzu's last modified for this entry | Re-fetch from Kuzu |
| `last_verified` is None | Treat as miss; re-fetch |

### Incremental Refresh Cost

- 1 Kuzu query for modified nodes (rangescan on index): ~5-20ms
- O(ΔN) memory for new entries

---

## Strategy 3: Event-Driven (Phase 2)

### Design Sketch

Not implemented in Phase 1. Documented here for architectural completeness.

```
FileSystem Watcher (e.g., watchdog, inotify)
       |
       | events: CREATED, MODIFIED, DELETED, MOVED
       v
  EventQueue (in-memory, bounded)
       |
       | debounce (500ms coalescing)
       v
  CacheManager.invalidate(category, key)
       |
       +--> NodeCacheStore: remove/update entry
       +--> HashCacheStore: mark as stale (recompute on next access)
       +--> EmbeddingCacheStore: evict entry for changed content_hash
```

### Challenges

- Filesystem events can arrive faster than the pipeline can process them
- Coalescing: 10 rapid writes to the same file should produce 1 invalidation
- Cross-process: if another process writes to the same Kuzu DB, event notification is non-trivial

---

## Persistence

### What Gets Persisted

| Store | Persisted? | Format | Why |
|-------|-----------|--------|-----|
| NodeCacheStore | No | — | Cheap to rebuild from Kuzu (1 query) |
| HashCacheStore | Optional | JSON Lines | Useful for large scans (>50K files) |
| EmbeddingCacheStore | Yes | NumPy .npz + JSON index | Expensive to recompute |
| NodeMetadataCacheStore | No | — | Cheap to rebuild from Kuzu |
| QueryCacheStore | Optional | JSON | Survives process restarts |
| RunStateStore | Yes | JSON Lines | Required for observability |

### Checkpoint File Layout

```
cache_checkpoint/
  VERSION                   # Schema version integer
  embeddings/
    index.json              # {content_hash + model → idx in .npy}
    vectors.npy             # (N, dim) float32 array
    metadata.json           # model_name, dimension, entry count, created_at
  queries/
    query_cache.json        # {query_key → {result_ids, ttl, cached_at}}
  run_state/
    run_state.jsonl         # Append-only log of pipeline runs
  hashes/
    hash_cache.jsonl        # Optional: path_hash → content_hash mappings
```

### VERSION File

Single integer. Incremented when the cache schema changes (e.g., adding a field to a cache entry). On version mismatch, all persisted caches are discarded and rebuilt.

```
3
```

### Serialization Details

#### EmbeddingCacheStore

```python
# index.json
{
    "entries": [
        {
            "content_hash": "abc123...",
            "model_name": "multilingual-e5-small",
            "vector_idx": 0,         # Row index in vectors.npy
            "access_count": 42,
            "created_at": 1715000000.0
        },
        ...
    ],
    "model_name": "multilingual-e5-small",
    "dimension": 384,
    "entry_count": 1500
}

# vectors.npy — contiguous float32 array, (N, 384)
# Load with numpy.load("vectors.npy")
```

#### QueryCacheStore

```json
{
    "queries": {
        "<sha256_of_canonical_query>": {
            "result_ids": [1, 2, 3, ...],
            "result_count": 42,
            "cached_at": 1715000000.0,
            "ttl_seconds": 300,
            "access_count": 7
        }
    },
    "created_at": 1715000000.0
}
```

#### RunStateStore

```jsonl
{"pipeline_name": "TaxonomyIngestionPipeline", "run_id": "...", "mode": "recreate", "started_at": 1715000000.0, "completed_at": 1715000010.0, "items_processed": 158, "status": "completed"}
{"pipeline_name": "IngestionPipeline", "run_id": "...", "mode": "incremental", "started_at": 1715000020.0, "completed_at": null, "items_processed": 0, "status": "running"}
```

### Checkpoint Lifecycle

```
 Pipeline Start
      |
      v
 CacheManager.initialize()
      ├── if checkpoint_path exists AND VERSION matches:
      │     load_checkpoint()
      │     ├── embeddings/ (warm vectors into EmbeddingCacheStore)
      │     ├── queries/    (warm into QueryCacheStore)
      │     ├── run_state/  (load latest into RunStateStore)
      │     └── hashes/     (optional: warm HashCacheStore)
      │
      └── if checkpoint_path missing OR VERSION mismatch:
            seed from Kuzu (paths, metadata)
            leave embeddings empty

 Pipeline Execution
      |
      v
 CacheManager is populated as pipeline stages run

 Pipeline Completion (success or failure)
      |
      v
 CacheManager.save_checkpoint()
      ├── write VERSION
      ├── if EmbeddingCacheStore non-empty:
      │     save vectors.npy (np.save)
      │     save index.json
      └── save query_cache.json
      └── append to run_state.jsonl
```

## Memory Management

### Per-Store Budget

| Store | Default Budget | Eviction Policy |
|-------|---------------|-----------------|
| NodeCacheStore | 157 nodes × ~2KB = ~314KB (cache 2× = ~1MB) | None (fixed-size map) |
| HashCacheStore | 100K entries | None (fixed-size map) |
| EmbeddingCacheStore | 512 MB (configurable) | LRU |
| NodeMetadataCacheStore | 10K entries | None (fixed-size map) |
| QueryCacheStore | 1000 entries | LRU + TTL |
| RunStateStore | 100 history entries | FIFO (oldest dropped) |

### Embedding LRU Eviction

```python
def evict_lru(self, target_bytes: int) -> int:
    """Evict least-recently-used entries until memory usage <= target_bytes."""
    if self._memory_usage <= target_bytes:
        return 0

    evicted = 0
    # Sort entries by access_count ascending (LRU)
    sorted_entries = sorted(
        self._entries.values(),
        key=lambda e: e.access_count,
    )
    for entry in sorted_entries:
        if self._memory_usage <= target_bytes:
            break
        del self._entries[entry.content_hash]
        self._memory_usage -= self._vector_size_bytes
        evicted += 1
    return evicted
```

## Edge Cases

### Cold Start

First ever pipeline run. No cache exists. Behavior:
- `CacheManager.initialize()` → checkpoint not found → seed from Kuzu (empty DB for first run) → all stores start empty
- Every path is unknown → CacheFilterStage filters nothing (correct — all paths are new)
- Every embedding is a cache miss → ONNX runs for all texts
- RunStateStore records "no previous run"

### Stale Checkpoint

After a software update, the cache VERSION is incremented:
- `load_checkpoint()` detects version mismatch → skips all persisted files
- `initialize()` treats cache as empty → rebuilds from Kuzu + ONNX
- Old checkpoint files are moved to `cache_checkpoint/archive/` for debugging

### Partial Checkpoint Corruption

One file in the checkpoint directory is corrupt (e.g., vectors.npy truncated):
- Load fails for that file only
- Other stores load normally
- Corrupt store starts empty
- Warning logged to RunStateStore

### Concurrent Pipeline Runs

Not supported in Phase 1 (pipelines execute sequentially). However, the checkpoint files must handle edge cases:

| Scenario | Handling |
|----------|----------|
| Two processes write checkpoints simultaneously | Last writer wins (acceptable for Phase 1) |
| Read while write in progress | Not possible in Phase 1 (sequential) |
| Disk full during checkpoint write | Catch IOError; log; continue without checkpoint |

### Pipeline Crash During Incremental Refresh

- `RunStateStore` records `status: "running"` with no `completed_at`
- On next pipeline start, `get_last_run()` returns an incomplete entry
- Pipeline detects this and prompts: clear caches (safe) or resume (risky)
- Default: clear and re-run in `recreate` mode

### Memory Pressure

If the system is low on memory:

| Pressure Level | Action |
|----------------|--------|
| Warning (>80% usage) | Evict EmbeddingCacheStore to 50% of budget |
| Critical (>90% usage) | Evict EmbeddingCacheStore entirely; disable query cache |
| OOM during cache operation | Catch exception; disable all caches for this pipeline run; retry without cache |

## Invalidation Rules Summary

| Event | Category Invalided | Strategy |
|-------|-------------------|----------|
| Node renamed | NodeMetadataCache | Update in-place (write-through) |
| Node deleted | NodeMetadataCache | Remove from cache |
| Node added | NodeMetadataCache | Add to cache |
| File content changed | HashCache, EmbeddingCache | Remove by path_hash; new hash on next read |
| File path changed | NodeCache | Remove old path node; insert new path node |
| Pipeline crashed | RunState | Detect on next init; offer clear |
| Model version changed | EmbeddingCache | Discard all entries (model_name mismatch) |
| Schema version changed | All persisted | Discard all checkpoints (VERSION mismatch) |
| Query TTL expired | QueryCache | Remove on next access (lazy) |
