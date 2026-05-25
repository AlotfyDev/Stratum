# Cache System

## Architecture

The cache layer sits between pipeline stages and Kuzu/FAISS to avoid redundant computation. It has three layers:

```
Pipeline Stages
      |
      v
CacheFilterStage  ---> classification + dedup
      |
      v
CacheManager (central orchestrator)
      |
      +--- NodeCacheStore (path-based node index)
      +--- HashCacheStore (content hash index)
      +--- EmbeddingCacheStore (vector cache)
      +--- NodeMetadataCacheStore (metadata per node)
      +--- QueryCacheStore (query result cache)
      +--- RunStateStore (pipeline history)
      |
      v
CachedEmbeddingAdapter (wraps ONNX embedder with EmbeddingCacheStore)
```

## CacheManager (`adapters/cache/_manager.py`)

Central orchestrator for all cache stores.

### Constructor

```python
cm = CacheManager(
    graph: GraphDBAdapter | None = None,
    config: CacheConfig | None = None,
    model_name: str = "",
)
```

### CacheConfig

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `enabled` | bool | True | Master switch |
| `checkpoint_path` | str | `./cache_checkpoint` | Directory for checkpoints |
| `embedding_cache_max_mb` | int | 512 | Max memory for embedding cache |
| `query_cache_max_entries` | int | 1000 | Max query cache entries |
| `query_cache_default_ttl_seconds` | int | 300 | Query cache TTL |
| `node_cache_seed_on_init` | bool | True | Seed from Kuzu on init |
| `persist_checkpoint_on_shutdown` | bool | True | Auto-save on close |
| `filter_mode` | str | `all` | Default filter mode |
| `eviction_policy` | str | `lru` | Eviction policy |
| `node_metadata_cache_ttl_seconds` | int | 3600 | Metadata TTL |

### Store Accessors

| Property | Type | Description |
|----------|------|-------------|
| `cm.nodes` | NodeCacheStore | In-memory node cache keyed by UUID + path |
| `cm.hashes` | HashCacheStore | Content hash cache |
| `cm.embeddings` | EmbeddingCacheStore | Vector embedding cache |
| `cm.metadata` | NodeMetadataCacheStore | Node metadata cache |
| `cm.queries` | QueryCacheStore | Query result cache |
| `cm.run_state` | RunStateStore | Pipeline run history |

### Lifecycle Methods

| Method | Description |
|--------|-------------|
| `initialize(mode)` | `recreate` clears all; `incremental` loads checkpoint + seeds from Kuzu |
| `refresh(categories)` | Re-seed nodes and metadata from Kuzu |
| `clear(categories)` | Clear specific or all stores |
| `save_checkpoint(path)` | Persist all stores to disk as JSON |
| `load_checkpoint(path)` | Load all stores from disk JSON |
| `invalidate(category, key)` | Remove single entry from nodes/hashes/queries |
| `flush_renames()` | Write cached rename changes to Kuzu (Path + Folder/File + cache update) |
| `set_model(model_name)` | Replace query cache for new model |
| `stats()` | Return size/hit/miss for all stores |

## Cache Stores (6)

### NodeCacheStore (`adapters/cache/_stores/node_store.py`)

In-memory key-value store for `NodeCacheEntry` objects.

| Method | Description |
|--------|-------------|
| `get_node(uuid)` | Lookup by UUID |
| `get_node_by_path(absolute_path)` | Lookup by normalized path |
| `get_nodes_by_type(node_type)` | Filter by type |
| `put_node(entry)` | Insert/update node |
| `put_batch(nodes)` | Batch insert |
| `remove_node(uuid)` | Remove and cleanup index |
| `handle_rename(old_path, new_path)` | Update path index for rename |
| `cascade_rename(old_path, new_path)` | Recursively rename children |
| `seed_from_kuzu(graph)` | Load all nodes from Kuzu into cache |
| `get_all_paths()` | Return all tracked paths |
| `save(path)` / `load(path)` | Persist/restore JSON |

### HashCacheStore

Content hash index. Maps `path_hash -> HashCacheEntry{content_hash, file_path, last_verified}`.

### EmbeddingCacheStore

LRU-limited cache of `content_hash -> float[]` vectors. Bounded by `embedding_cache_max_mb`. Saves/loads from checkpoint.

### NodeMetadataCacheStore

Secondary metadata cache rebuilt from NodeCacheStore.

### QueryCacheStore

TTL-based query result cache. Keyed by `(query_key, model_name)`. Configurable `max_entries` and `default_ttl`. Saves/loads from checkpoint.

### RunStateStore

Pipeline execution history. Records `RunStateEntry{pipeline_name, status, nodes_created, nodes_updated, ...}`. Supports `get_history(pipeline, limit)` and metadata key-value store (used by GitCommitGate for tracking last known commit).

## CacheFilterStage (`adapters/cache/_stages/cache_filter.py`)

Classifies paths against cached state using set operations.

### Path Classification Categories

| Category | Description |
|----------|-------------|
| `new` | In scan results but not in cache |
| `active` | In both — unchanged (skip processing) |
| `changed` | In both but content hash or embedding differs |
| `deleted` | In cache but missing from scan |
| `unknown` | In cache taxonomy but not in path index |

### Classification Pipeline

```python
stored_paths = cache.nodes.get_all_paths()  # normalize set
norm_scanned = {normalize(p) for p in scanned}

active   = norm_scanned & stored_paths   # in both
new      = norm_scanned - stored_paths   # scan only
deleted  = stored_paths - norm_scanned   # cache only
```

For `active` paths, the stage also checks content hash and embedding cache to distinguish `active` (unchanged) from `changed` (needs reprocessing).

## CachedEmbeddingAdapter (`adapters/cache/_stages/cached_embedding.py`)

Wraps an `EmbeddingAdapter` with `EmbeddingCacheStore` lookup:

1. For each text, compute `SHA256(text)` as cache key
2. Check `EmbeddingCacheStore.get(content_hash, model_name)`
3. Cache hit -> return cached vector
4. Cache miss -> call inner embedder, store result, return

```python
cached_embedder = CachedEmbeddingAdapter(inner_embedder, cache_manager.embeddings)
embeddings = cached_embedder.embed(texts)  # auto-cached
```

## Checkpoint Save/Load

Format: directory with per-store JSON files:
```
checkpoint_dir/
  VERSION              # schema version integer
  nodes_cache.json     # NodeCacheStore
  hash_cache.json      # HashCacheStore
  embedding_cache.json # EmbeddingCacheStore
  metadata_cache.json  # NodeMetadataCacheStore
  query_cache.json     # QueryCacheStore
  run_state.json       # RunStateStore
```

Schema versioning ensures incompatible checkpoints are silently ignored.

## Git Integration

### GitCommitGate (`adapters/cache/_stages/git_gate.py`)

Checks if `git HEAD` has changed since last pipeline run. If unchanged, sets `payload["git_skip_pipeline"] = True` to short-circuit all downstream stages.

**Modes**:
| Mode | Behavior |
|------|----------|
| `off` | Skip git check entirely |
| `commit_gate` | Check HEAD commit, skip if unchanged |
| `diff` | Commit gate + run diff on change |
| `full` | Commit gate + diff + everything |
| `auto` | Auto-select based on git availability |

### GitDiffStage (`adapters/cache/_stages/git_diff.py`)

Runs `git diff --name-status --find-renames=N%` between `HEAD~1` and `HEAD` (falls back to diff against empty tree for single-commit repos).

**Change types** detected: `ADDED`, `MODIFIED`, `DELETED`, `RENAMED`, `COPIED`

For **renamed** files, triggers `handle_rename` and `cascade_rename` in NodeCacheStore, then flushes to Kuzu via `flush_renames()`.
