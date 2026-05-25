# Cache Model

The cache system is implemented in `adapters/cache/` and orchestrates six categories of cache stores through a central `CacheManager`. Detailed adapter interfaces are in [System_Layers/11_cache_layer.md](System_Layers/11_cache_layer.md).

## Six Cache Categories

| Store | Class | Purpose | Keyed By |
|-------|-------|---------|----------|
| Node | `NodeCacheStore` | `FileSystemNode` objects, path lookups, type queries | UUID, absolute path, node type |
| Hash | `HashCacheStore` | Path-to-content-hash mapping for change detection | `path_hash` |
| Embedding | `EmbeddingCacheStore` | Cached embedding vectors with LRU eviction | `(content_hash, model_name)` |
| Metadata | `NodeMetadataCacheStore` | Node metadata (timestamps, states) | UUID |
| Query | `QueryCacheStore` | Query result cache with TTL-based expiry | Query key string |
| Run State | `RunStateStore` | Pipeline run tracking (started_at, status, counts) | Pipeline name |

## CacheManager

`CacheManager` is the central orchestrator. It initializes all stores, provides property accessors, and supports lifecycle operations:

```python
class CacheManager:
    def __init__(self, graph=None, config=None):
        self._nodes = NodeCacheStore()
        self._hashes = HashCacheStore()
        self._embeddings = EmbeddingCacheStore(max_memory_mb=512)
        self._metadata = NodeMetadataCacheStore()
        self._queries = QueryCacheStore(max_entries=1000, default_ttl=300)
        self._run_state = RunStateStore()
```

### Lifecycle

| Method | Behavior |
|--------|----------|
| `initialize(mode)` | Recreate (clear all) or incremental (load checkpoint) |
| `refresh(categories)` | Re-seed node cache from Kuzu graph |
| `clear(categories)` | Clear all or selected stores |
| `save_checkpoint(path)` | Persist embeddings + run state to disk |
| `load_checkpoint(path)` | Restore embeddings + run state from disk |
| `invalidate(category, key)` | Targeted invalidation by category and key |
| `stats()` | Hit/miss counts, sizes, memory usage |

## When to Use Cache vs Direct Adapter

| Scenario | Use Cache | Use Direct Adapter |
|----------|-----------|-------------------|
| Hot path lookups (frequent same node) | `NodeCacheStore.get_node()` | — |
| One-time scan of new paths | — | `PathScanner.scan()` |
| Repeated embedding of same content | `EmbeddingCacheStore.get()` | — |
| First-time embedding of new content | — | `EmbeddingAdapter.embed()` |
| Query result with short TTL | `QueryCacheStore.get()` | — |
| Complex graph query (unique) | — | `GraphDBAdapter.execute()` |
| Change detection across runs | `HashCacheStore` | — |
| Pipeline checkpoints | `RunStateStore` | — |
| Vector similarity search | — | `VectorIndexAdapter.search()` |
| Metadata queries | `NodeMetadataCacheStore` | — |

## Cache Filter Stage

The `CacheFilterStage` (used in `IngestionPipeline` and `TaxonomyIngestionPipeline`) checks items against cache before processing:

```python
class CacheFilterStage(Stage):
    def __init__(self, cache_manager, filter_mode="all"):
        ...
```

Filter modes:
- `"all"` — check nodes, hashes, and embeddings
- `"nodes"` — check node cache only
- `"hashes"` — check hash store only
- `"embeddings"` — check embedding store only

Items already cached are skipped. Only uncached items proceed to downstream stages (parse, embed, store).

## Eviction and Invalidation

| Policy | Where Used | Mechanism |
|--------|-----------|-----------|
| `LRU` | `EmbeddingCacheStore` | Ordered list; oldest evicted when memory exceeds `max_memory_mb` |
| `TTL` | `QueryCacheStore` | `prune_expired()` runs on put; stale entries removed on get |
| `ON_WRITE` | Pipeline stages | `HashCacheStore` updated on content change |
| `VERSION_BASED` | Planned | Based on `node.version` bump |

## Configuration

```python
@dataclass
class CacheConfig:
    enabled: bool = True
    checkpoint_path: str = "./cache_checkpoint"
    embedding_cache_max_mb: int = 512
    query_cache_max_entries: int = 1000
    query_cache_default_ttl_seconds: int = 300
    node_cache_seed_on_init: bool = True
    persist_checkpoint_on_shutdown: bool = True
    filter_mode: str = "all"
    eviction_policy: str = "lru"
```
