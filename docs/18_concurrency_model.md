# Concurrency Model

## Current State: Sequential, Single-Threaded

All pipelines execute synchronously in a single thread. Stage composition is linear:

```python
class PathPipeline(Pipeline):
    def run(self, input_data=None, /):
        payload = {"source": self._root_dir}
        for stage in self.stages:          # Sequential, same thread
            payload = stage.execute(payload)
        return ...

class IngestionPipeline(Pipeline):
    def run(self, items=None, source=None, /):
        payload = {}
        ...
        for stage in self.stages:          # Sequential, same thread
            payload = stage.execute(payload)
        return ...
```

No `threading`, `asyncio`, or `concurrent.futures` usage exists in the codebase.

## Cache Store Thread Safety

Cache stores (`NodeCacheStore`, `EmbeddingCacheStore`, `HashCacheStore`, `QueryCacheStore`, etc.) use plain `dict` data structures **without locks**:

```python
class NodeCacheStore:
    def __init__(self):
        self._nodes: dict[str, NodeCacheEntry] = {}   # No threading.Lock
        self.by_path: dict[str, str] = {}              # No threading.Lock
```

These stores are **not safe for concurrent access**. If parallelism is introduced later, each store will need internal locks or must be replaced with thread-safe structures.

## Kuzu Transaction Isolation

The `KuzuGraphAdapter` wraps the Kuzu embedded graph database. Each operation (`execute`, `insert_node`, `update_node`) auto-commits within its own transaction:

```python
class KuzuGraphAdapter:
    def __init__(self, database_path: str = ":memory:"):
        self._db = kuzu.Database(database_path)
        self._conn = kuzu.Connection(self._db)   # Single connection
```

Kuzu supports snapshot isolation, but the current adapter does not explicitly manage multi-statement transactions or hold locks across calls.

## FAISS Vector Index

FAISS `IndexIDMap` is **single-threaded by design**. The current `FaissVectorIndexAdapter` performs all operations (`add`, `remove`, `search`) on the calling thread:

```python
class FaissVectorIndexAdapter:
    def add(self, vectors, ids, /):
        self.index.add_with_ids(vectors, ...)   # Single-threaded
```

For production deployments, FAISS can wrap IVF or HNSW indices that benefit from parallel build, but these are not configured.

## Pipeline Isolation

Each pipeline instance owns its own graph database and vector index:

```python
class PathPipeline(Pipeline):
    def __init__(self, graph: KuzuGraphAdapter, ...):
        ...

class IngestionPipeline(Pipeline):
    def __init__(self, embedder, graph, vector_index, ...):
        ...
```

Instances do **not share mutable state**. Kuzu databases are either `:memory:` or file-backed. FAISS indices are held in-process. If two pipelines share a Kuzu database path, the second `kuzu.Database()` call will fail or produce undefined behavior.

## Future Considerations

| Area | Current | Future |
|------|---------|--------|
| Stage execution | Sequential | Thread pool for parser stages, async for I/O |
| Cache stores | No locks | `threading.Lock` per store, or `cachetools` |
| Kuzu adapter | Auto-commit | Explicit `BEGIN`/`COMMIT` with rollback on error |
| FAISS | Single-threaded | IVF/IVFPQ with `nprobe` for parallel search |
| Pipeline sharing | No shared state | Immutable pipeline config, each run gets fresh adapters |

## Design Principle

Pipelines and their adapters are designed for **isolation first**. Parallelism can be added at the pipeline-runner level (multiple pipelines running independently) without changing internal stage logic. Shared-state parallelism (e.g., one Kuzu DB with concurrent writers) would require explicit locking or Kuzu's built-in multi-connection support.
