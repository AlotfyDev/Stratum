# Cache Architecture and API — Design Spec

## Module Structure

```
adapters/
  cache/
    __init__.py              # Public exports (CacheManager, CacheFilterStage)
    _manager.py              # CacheManager — orchestrator
    _stores/
      node_store.py          # NodeCacheStore
      hash_store.py          # HashCacheStore
      embedding_store.py     # EmbeddingCacheStore
      metadata_store.py      # NodeMetadataCacheStore
      query_store.py         # QueryCacheStore
      run_state_store.py     # RunStateStore
    _stages/
      cache_filter.py        # CacheFilterStage (consumed by both pipelines)
    _persistence.py          # Save/load in-memory caches to disk
```

## Architecture Overview

```
 Pipeline Invocation
        |
        v
  CacheManager (singleton per session)
        |
        |-- NodeCacheStore ............. CacheFilterStage reads (by path)
        |-- HashCacheStore ............ DiffPipeline writes/reads
        |-- EmbeddingCacheStore ....... EmbedStage reads (skip ONNX on hit)
        |-- NodeMetadataCacheStore .... TaxonomyQueryStage, ClassifyUnit read (indexes only)
        |-- QueryCacheStore ........... QueryPipeline reads/writes
        |-- RunStateStore ............. All pipelines write on completion
        |
        v
  Cache Persistence (disk checkpoint for restart recovery)
```

## CacheManager API

```python
class CacheManager:
    """Central orchestrator for all cache stores."""

    def __init__(
        self,
        graph: GraphDBAdapter | None = None,
        config: CacheConfig | None = None,
    ) -> None:
        ...

    # ── Store accessors ──

    @property
    def nodes(self) -> NodeCacheStore: ...
    @property
    def hashes(self) -> HashCacheStore: ...
    @property
    def embeddings(self) -> EmbeddingCacheStore: ...
    @property
    def metadata(self) -> NodeMetadataCacheStore: ...
    @property
    def queries(self) -> QueryCacheStore: ...
    @property
    def run_state(self) -> RunStateStore: ...

    # ── Lifecycle ──

    def initialize(self, mode: str = "incremental") -> None:
        """Warm up caches from Kuzu (nodes, metadata) or disk (embeddings, queries).
        In 'recreate' mode, clear all stores first."""

    def refresh(self, categories: list[str] | None = None) -> None:
        """Selectively refresh specified categories from source of truth."""

    def clear(self, categories: list[str] | None = None) -> None:
        """Clear specified categories. None = clear all."""

    def save_checkpoint(self, path: str | None = None) -> None:
        """Persist warm caches (embeddings, queries, run state) to disk."""

    def load_checkpoint(self, path: str | None = None) -> None:
        """Restore caches from disk checkpoint."""

    def invalidate(self, category: str, key: str) -> None:
        """Invalidate a single cache entry."""

    def stats(self) -> dict[str, Any]:
        """Return per-store hit/miss counts, sizes, memory usage."""
```

## Individual Store APIs

### NodeCacheStore

```python
class NodeCacheStore:
    def get_node(self, uuid: str) -> NodeCacheEntry | None: ...
    def get_node_by_path(self, absolute_path: str) -> NodeCacheEntry | None: ...
    def get_nodes_by_type(self, node_type: str) -> list[NodeCacheEntry]: ...
    def put_node(self, node: NodeCacheEntry) -> None: ...
    def put_batch(self, nodes: list[NodeCacheEntry]) -> None: ...
    def remove_node(self, uuid: str) -> None: ...
    def size(self) -> int: ...
    def clear(self) -> None: ...
    def seed_from_kuzu(self, graph: GraphDBAdapter) -> int:
        """Query Kuzu for all TaxonomyNode objects and populate cache.
        Returns count of loaded entries."""

    # Indexes
    @property
    def by_path(self) -> dict[str, str]: ...       # absolute_path → uuid
    @property
    def by_type(self) -> dict[str, list[str]]: ...  # node_type → [uuids]
```

### HashCacheStore

```python
class HashCacheStore:
    def has_content_hash(self, content_hash: str) -> bool: ...
    def has_path_hash(self, path_hash: str) -> bool: ...
    def get_by_path_hash(self, path_hash: str) -> HashCacheEntry | None: ...
    def get_by_content_hash(self, content_hash: str) -> list[HashCacheEntry]: ...
    def put(self, entry: HashCacheEntry) -> None: ...
    def put_batch(self, entries: list[HashCacheEntry]) -> None: ...
    def remove_by_path(self, path_hash: str) -> None: ...
    def clear(self) -> None: ...
```

### EmbeddingCacheStore

```python
class EmbeddingCacheStore:
    def has(self, content_hash: str, model_name: str) -> bool: ...
    def get(self, content_hash: str, model_name: str) -> list[float] | None: ...
    def put(self, content_hash: str, model_name: str, vector: list[float]) -> None: ...
    def put_batch(self, entries: list[EmbeddingCacheEntry]) -> None: ...
    def find_similar(
        self, query_vector: list[float], threshold: float, k: int
    ) -> list[tuple[str, float]]:
        """Brute-force cosine similarity across cached vectors.
        Used when exact hash misses but similar content may have been embedded."""
    def clear(self) -> None: ...
    def save(self, path: str) -> None: ...
    def load(self, path: str) -> None: ...

    # Memory management
    @property
    def memory_usage_bytes(self) -> int: ...
    def evict_lru(self, target_bytes: int) -> int:
        """Evict least-recently-used entries until under target. Returns count evicted."""
```

### NodeMetadataCacheStore

```python
class NodeMetadataCacheStore:
    """Lightweight index cache — no full node objects."""
    def get_uuid_by_path(self, absolute_path: str) -> str | None: ...
    def get_name_by_uuid(self, uuid: str) -> str | None: ...
    def get_uuids_by_type(self, node_type: str) -> list[str]: ...
    def get_type_by_uuid(self, uuid: str) -> str | None: ...
    def rebuild_from(self, node_store: NodeCacheStore) -> None: ...
    def clear(self) -> None: ...
```

### QueryCacheStore

```python
class QueryCacheStore:
    def get(self, query_key: str) -> QueryCacheEntry | None: ...
    def put(self, entry: QueryCacheEntry) -> None: ...
    def invalidate(self, query_key: str) -> None: ...
    def invalidate_all(self) -> None: ...
    def clear(self) -> None: ...
    def prune_expired(self) -> int: ...
```

### RunStateStore

```python
class RunStateStore:
    def get_last_run(self, pipeline_name: str) -> RunStateEntry | None: ...
    def get_history(self, pipeline_name: str, limit: int = 10) -> list[RunStateEntry]: ...
    def record_run(self, entry: RunStateEntry) -> None: ...
    def get_metadata(self, key: str) -> str | None: ...
    def set_metadata(self, key: str, value: str) -> None: ...
    def clear(self) -> None: ...
```

## CacheFilterStage

A new stage inserted at the front of both taxonomy and content ingestion pipelines:

```
 TaxonomyIngestionPipeline (with cache)
   ├── Stage 0: CacheFilterStage (NEW — optional)
   ├── Stage 1: TaxonomyLoadStage
   ├── Stage 2: EmbedStage
   ├── Stage 3: TaxonomyGraphStorageStage
   └── Stage 4: VectorIndexStage

 IngestionPipeline (with cache)
   ├── Stage 0: CacheFilterStage (NEW — optional)
   ├── Stage 1: LoaderStage / ParseAndCollectStage
   ├── Stage 2: EmbedStage
   ├── Stage 3: GraphStorageStage
   └── Stage 4: VectorIndexStage
```

### CacheFilterStage Behavior

```python
class CacheFilterStage(Stage):
    """Filters out items already known to the cache, reducing downstream work."""

    def __init__(
        self,
        cache_manager: CacheManager,
        filter_mode: str = "all",   # "nodes" | "hashes" | "embeddings" | "all"
    ) -> None:
        ...

    def execute(self, payload: dict) -> dict:
        # Reads payload["items"]
        # Cross-references against NodeCacheStore / HashCacheStore / EmbeddingCacheStore
        # Removes items that are fully cached (path known + hash unchanged + embedding cached)
        # Marks remaining items in payload["uncached_items"]
        # Sets payload["cache_hits"] = count of skipped items
        return payload
```

### Context Contract Extensions

With CacheFilterStage in the pipeline, the following keys are added to the payload:

| Key | Type | Set by | Description |
|-----|------|--------|-------------|
| `uncached_items` | `list[dict]` | CacheFilterStage | Items that passed through (cache miss) |
| `cache_hits` | `int` | CacheFilterStage | Items skipped because cache already has them |
| `cache_filter_mode` | `str` | CacheFilterStage | Which categories were checked |
        | `node_cache_seeded` | `bool` | CacheManager.init | Whether node cache was warmed from Kuzu |

## Cache-to-Adapter Interaction

### With Kuzu (GraphDBAdapter)

| Operation | With Cache | Without Cache |
|-----------|-----------|---------------|
| Lookup node by UUID | dict O(1) | `MATCH (n:TaxonomyNode {id: $id})` |
| List all nodes by type | filter on cached list O(N) | `MATCH (n:TaxonomyNode)-[:has_node_type]->(:NodeType {name: $t})` |
| Check if path exists | NodeCacheStore.get_node_by_path(path) O(1) | `MATCH (n:TaxonomyNode)-[:has_node_type]->(:NodeType {name: "path"}) WHERE n.absolute_path = $p` |
| Get children of node | parent_index O(1) | `MATCH (n)-[:CONTAINS]->(c)` |

**Sync strategy:** Cache is seeded from Kuzu once at pipeline start. During pipeline execution, CacheManager listens for write operations (via a callback or by being passed the same GraphDBAdapter reference). After TaxonomyGraphStorageStage completes, CacheManager refreshes its stores from the latest Kuzu state.

### With FAISS (VectorIndexAdapter)

The EmbeddingCacheStore is separate from the FAISS index:

- **FAISS** is the persistent, disk-backed similarity index for the **query path** (find similar nodes)
- **EmbeddingCacheStore** is the ephemeral, content_hash-keyed cache for the **embedding path** (skip ONNX inference)

These two stores have overlapping data but different access patterns:

```
                ONNX Model
                    |
                    v
           Embedding Vectors
           /                \
          v                  v
  EmbeddingCacheStore     FAISS Index
  (hash-keyed, LRU)      (similarity search)
  Purpose: skip re-embed  Purpose: find similar
```

### With ONNX (EmbeddingAdapter)

CacheManager wraps EmbeddingAdapter:

```python
class CachedEmbeddingAdapter(EmbeddingAdapter):
    """Decorator that checks EmbeddingCacheStore before calling ONNX."""

    def __init__(self, inner: EmbeddingAdapter, cache: EmbeddingCacheStore) -> None:
        self._inner = inner
        self._cache = cache

    def embed(self, texts: list[str]) -> np.ndarray:
        # For each text:
        #   compute content_hash
        #   if in EmbeddingCacheStore: copy vector (no ONNX)
        #   else: call self._inner.embed() for uncached texts only
        # Return full array in original order
        ...

    def embed_query(self, text: str) -> np.ndarray:
        # Single-query path: check cache, fall back to ONNX
        ...
```

## Insertion into TaxonomyIngestionPipeline

```python
class TaxonomyIngestionPipeline(Pipeline):
    def __init__(
        self,
        embedder: EmbeddingAdapter,
        graph: GraphDBAdapter,
        vector_index: VectorIndexAdapter,
        loader: TaxonomyLoader | None = None,
        dimension: int = 384,
        mode: Literal["recreate", "incremental"] = "recreate",
        cache_manager: CacheManager | None = None,  # NEW
    ) -> None:
        self._vector_index = vector_index
        self._mode = mode
        stages: list[Stage] = []

        if cache_manager is not None:                          # NEW
            stages.append(CacheFilterStage(cache_manager))     # NEW
            embedder = CachedEmbeddingAdapter(                  # NEW
                embedder, cache_manager.embeddings              # NEW
            )                                                   # NEW

        if loader is not None:
            stages.append(_TaxonomyLoadStage(loader))

        stages += [_EmbedStage(embedder)]

        if mode == "incremental":
            stages.append(_TaxonomyDiffStage(graph))

        stages.append(_TaxonomyGraphStorageStage(graph, dimension, mode))
        stages.append(_VectorIndexStage(vector_index))
        super().__init__(stages)
```

## CacheConfig

```python
@dataclass
class CacheConfig:
    enabled: bool = True
    checkpoint_path: str = "./cache_checkpoint"
    embedding_cache_max_mb: int = 512
    query_cache_max_entries: int = 1000
    query_cache_default_ttl_seconds: int = 300
    node_metadata_cache_ttl_seconds: int = 3600
    node_cache_seed_on_init: bool = True
    persist_checkpoint_on_shutdown: bool = True
    filter_mode: str = "all"          # "nodes" | "hashes" | "embeddings" | "all"
    eviction_policy: str = "lru"      # "lru" | "ttl" | "none"
```

## Error Handling

| Failure Mode | Behavior |
|-------------|----------|
| Kuzu query fails during node seed | Log error; node cache operates empty (all misses → correct but slower) |
| Checkpoint file corrupt | Treat as empty; log warning; continue |
| EmbeddingCacheStore OOM | Evict aggressively; if still OOM, disable caching for embeddings |
| Concurrent write to run state file | Retry with backoff (max 3 attempts); fall back to no-op |
| TTL value negative | Clamp to 0 (immediate expiry) |
