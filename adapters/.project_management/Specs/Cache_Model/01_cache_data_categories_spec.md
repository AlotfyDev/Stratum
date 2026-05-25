# Cache Data Categories — Design Spec

## Problem

Today, every pipeline invocation re-queries Kuzu for node metadata, re-computes embeddings from raw text, and re-scans the filesystem for paths already seen. There is no intermediate storage between pipeline runs. As the filesystem scales (10K+ files, 500+ taxonomy nodes), the cost of repeated computation dominates runtime.

## Categories Overview

| # | Category | Content | Match Strategy | Purpose |
|---|----------|---------|---------------|---------|
| 1 | **Nodes** | Full TaxonomyNode objects: id, name, type, path, domain, status, description, source_file | Key = UUID, also indexed by path string | Avoid Kuzu query entirely on cache hit |
| 2 | **Node Metadata** | Lightweight indexes: path → uuid, uuid → name, node_type → [UUIDs] | Text hash or string match | Fast filtering before reading full node |
| 3 | **Embeddings** | float32[384] vectors | Key = sha256(text) | Avoid ONNX recomputation |
| 4 | **Text Hashes** | sha256(content) per file | Key = absolute path | Detect content changes |
| 5 | **Query Cache** | Queries + results | Exact query string | Speed up repeated searches |
| 6 | **Run State** | Timestamps, counters | Last run key | Avoid full diff |

---

## Category 1: Nodes

> **Note:** `FileNode` was renamed to `ContentNode` in the taxonomy (C-06). ContentNode links to `AbsolutePath` via the `ASSOCIATED_WITH` relationship. `FileSystemNode.absolute_path` (string property) was removed — path information is now accessed via graph edge traversal.

### Data Model

```
NodeCacheEntry:
  uuid: str                    # TaxonomyNode UUID
  name: str
  node_type: str               # NodeType enum value (class, content, path, etc.)
  domain: str
  status: str
  source_file: str
  parent_id: str | None
  description: str
  absolute_path: str | None    # Populated for NodeType.PATH nodes
  relative_path: str | None    # Populated for NodeType.PATH nodes
  path_hash: str | None        # SHA256 of absolute_path (for PATH nodes)
  embedding_id: str | None
  lifecycle_state: str         # active / deprecated / deleted
  children: list[str]          # Child UUIDs
  last_synced: float
```

### Storage

- Primary: `dict[str, NodeCacheEntry]` keyed by UUID
- Secondary indexes:
  - `by_path: dict[str, str]` — absolute_path → UUID (for PATH nodes)
  - `by_type: dict[str, list[str]]` — node_type → list of UUIDs

### Match Strategy

| Method | Key | Speed | Consumer |
|--------|-----|-------|----------|
| UUID lookup | uuid | O(1) hash lookup | TaxonomyQueryStage, ClassifyUnit |
| Path string lookup | absolute_path | O(1) via by_path index | CacheFilterStage |
| Filter by node_type | node_type | O(1) via by_type index | ClassifyUnit, TaxonomyQueryStage |

### What This Replaces

The Nodes cache replaces what was previously the **PathCacheStore** and the **full NodeMetadataCacheStore**. All TaxonomyNode objects (including Path, AbsolutePath, RelativePath) live here. NodeType.PATH nodes are indexed by path string for fast CacheFilterStage lookups.

### Lifecycle

- Populated during pipeline initialization via: `MATCH (n:TaxonomyNode) RETURN n.*`
- Incrementally updated after incremental pipeline runs
- Cleared on full rebuild

### Edge Cases

| Case | Handling |
|------|----------|
| Node deleted in Kuzu | Stale entry; next seed_from_kuzu detects miss and removes |
| Node renamed | Atomically update entry and by_name index |
| Path case mismatch (Windows) | Normalize to lowercase before indexing in by_path |
| Path with trailing slash | Normalize: strip trailing separator except for root |

---

## Category 2: Node Metadata Cache

### Data Model

```
NodeMetadataIndex:
  path_to_uuid: dict[str, str]           # absolute_path → UUID
  uuid_to_name: dict[str, str]           # UUID → name
  type_to_uuids: dict[str, list[str]]    # node_type → [UUIDs]
  uuid_to_type: dict[str, str]           # UUID → node_type
```

### Storage

In-memory lightweight dicts only. No full node objects — this is a pure index layer.

### Match Strategy

| Query Type | Method | Consumer |
|------------|--------|----------|
| Get UUID by path | path_to_uuid lookup (O(1)) | CacheFilterStage |
| Get name by UUID | uuid_to_name lookup (O(1)) | TaxonomyQueryStage |
| Get all UUIDs of a node_type | type_to_uuids lookup (O(1)) | ClassifyUnit |
| Get node_type of a UUID | uuid_to_type lookup (O(1)) | TaxonomyQueryStage |

### What This Saves

Fast filtering without loading full node objects. Used as a first-pass filter before deciding whether to hit the full Nodes cache or Kuzu.

### Consistency Model

- Rebuilt alongside Nodes cache on seed
- Read-only during pipeline execution (updated lazily on refresh)
- Staleness window: valid for duration of single pipeline execution

### Edge Cases

| Case | Handling |
|------|----------|
| Path indexed but node not in Nodes cache | Treat as cache miss for full node; index entry is stale |
| Multiple UUIDs for same node_type | List in type_to_uuids is accurate |

---

## Category 3: Embedding Cache

### Data Model

```
EmbeddingCacheEntry:
  content_hash: str           # SHA256 of the text that was embedded
  vector: list[float]         # float32 embedding vector (384-dim)
  model_name: str             # Which model produced this vector
  model_version: str          # Model version identifier
  created_at: float           # Unix timestamp
  access_count: int           # LRU eviction counter
```

### Storage

- Primary: `dict[str, EmbeddingCacheEntry]` keyed by `content_hash`
- FAISS index checkpoint file on disk (for recoverability, not primary cache)

### Match Strategy: Hybrid

| Scenario | Method | Why |
|----------|--------|-----|
| Exact text match (same content) | content_hash lookup | O(1), no computation |
| Similar but not identical text | Embedding-based (cosine similarity) | Fuzzy match; find nearest vector in cache |
| First-time text | Neither | Must compute new embedding |

**Default path: text-hash match.** The embedding cache is checked by content_hash first. Only when content_hash misses do we consider embedding-based matching (for deduplication of near-identical texts).

### What This Saves

Today: TaxonomyIngestionPipeline calls `ONNXEmbeddingAdapter.embed()` for every node every time.
With cache: if the text hash is known, we skip the ONNX inference (CPU-bound, ~30ms per 32 texts).

### Invalidation

| Event | Action |
|-------|--------|
| Content changes | content_hash changes → cache miss → recompute |
| Model changes (e.g. v1→v2) | Entry has stale model_name → recompute |
| LRU eviction | Remove least-recently-accessed entries when memory threshold exceeded |

### Edge Cases

| Case | Handling |
|------|----------|
| Same text, different model | Two entries with different model_name keys; kept separately |
| Zero-vector | Never cached; indicates empty text |
| Truncated text (>512 tokens) | Cache the hash of the truncated string (what was actually embedded) |
| Dimension mismatch on reload | Discard cache if dimension != current model dimension |

---

## Category 4: Text Hash Cache

### Data Model

```
HashCacheEntry:
  file_path_hash: str         # SHA256 of absolute path
  content_hash: str           # SHA256 of file content
  content_size: int           # Bytes
  last_verified: float        # Last time hash was confirmed fresh
  encoding: str | None        # Detected encoding
```

### Match Strategy: Text-Based (Exact)

| Method | Key | Speed | Notes |
|--------|-----|-------|-------|
| content_hash comparison | content_hash | O(1) | Detects identical content across different paths |
| path_hash + content_hash | tuple | O(1) | Detects content change at a specific path |

### Interaction with DiffPipeline

The `DetectContentChanges` stage in DiffPipeline:
1. Loads current content_hash per path from this cache
2. Re-computes hash for paths whose mtime has changed
3. Entries with unchanged hash + unchanged mtime are skipped entirely (no I/O)

### Collision Handling

If `path_hash` matches but `content_hash` differs: content changed, cache is stale — update entry.
If `path_hash` differs but `content_hash` matches: identical content at new path — cache hit for embedding.

### Edge Cases

| Case | Handling |
|------|----------|
| Empty file | content_hash of empty string is a valid known value; cache it |
| Binary file | Hash is computed on raw bytes; stored as hex string |
| Encoding change without content change | Not detectable by hash alone; requires mtime check |

---

## Category 5: Query Cache

### Data Model

```
QueryCacheEntry:
  query_key: str              # Serialized query signature (normalized SQL or query plan hash)
  result_ids: list[int]       # Kuzu node IDs or FAISS IDs
  result_count: int
  cached_at: float
  ttl_seconds: int
  access_count: int
```

### Match Strategy: Text-Based (Exact)

| Method | Key | Speed |
|--------|-----|-------|
| Normalized query string hash | SHA256 of canonical form | O(1) |

Only exact match. Query semantics must be byte-identical after normalization (parameterized queries canonicalized to the same string).

### TTL Policy

| Query Type | Default TTL | Rationale |
|------------|-------------|-----------|
| Static taxonomy queries (name lookup) | 1 hour | Rarely changes between runs |
| Dynamic content queries (recent files) | 30 seconds | Content changes frequently |
| Aggregation queries (stats) | 5 minutes | Derived data, tolerable staleness |

### Invalidation

- TTL expiry (lazy: checked on access)
- Explicit invalidation on taxonomy mutation
- LRU eviction when cache exceeds max entries (default 1000)

### Edge Cases

| Case | Handling |
|------|----------|
| Parameterized query (WHERE name = $x) | Normalize: replace parameter values with placeholders before hashing |
| Query with ORDER BY + LIMIT | Included in canonical form; different LIMIT = different cache entry |
| Query returning stale data | Acceptable within TTL; caller can bypass via `cache_bypass=True` |

---

## Category 6: Run State

### Data Model

```
RunStateEntry:
  pipeline_name: str
  run_id: str                  # UUID of this specific run
  mode: str                    # "recreate" | "incremental"
  started_at: float
  completed_at: float | None
  items_processed: int
  nodes_created: int
  nodes_updated: int
  edges_created: int
  errors: list[str]
  status: str                  # "running" | "completed" | "failed"
```

### Storage

- In-memory for the current session
- Disk-persisted as JSON Lines (`run_state.jsonl`) for observability across restarts

### Match Strategy: Not Applicable

This is not a lookup cache — it is a run-log. Match semantics do not apply. The cache is append-only with a read-latest operation.

### Use Cases

1. **Resume after crash**: Check last run state to determine if cleanup is needed
2. **Progress reporting**: CLI presenter reads current run state
3. **Idempotency check**: If the same pipeline mode ran successfully since last filesystem change, skip entirely

### Edge Cases

| Case | Handling |
|------|----------|
| Crash mid-pipeline | `status` remains "running"; next invocation detects this and prompts cleanup |
| Concurrent pipeline executions | File-lock the run state file |
| Corrupted run state file | Treat as empty; log warning |

---

## How Path Fits In

**Path is a NodeType (`NodeType.PATH`), not a cache category.**

`AbsolutePath` and `RelativePath` are subclasses of the Path taxonomy node. They are cached under the **Nodes** category alongside all other `TaxonomyNode` instances.

The `by_path` secondary index in `NodeCacheStore` enables fast lookups by absolute path string (used by `CacheFilterStage`), eliminating the need for a separate `PathCacheStore`.

ContentNode (formerly `FileNode`) links to `AbsolutePath` via the `ASSOCIATED_WITH` relationship, replacing:
- The old `Path.associated_file_id` property (direction was reversed)
- The old `FileSystemNode.absolute_path` string property (removed entirely)

This means:
- **No separate `PathCacheStore`** — path nodes live in `NodeCacheStore` alongside all other TaxonomyNodes
- **`NodeCacheStore.get_node_by_path(path)`** replaces `PathCacheStore.is_known(path)`
- **`NodeType.PATH`** is the correct home for `Path`/`AbsolutePath`/`RelativePath`
- **`ContentNode`** replaces the old `FileNode` naming

---

## Comparison with Previous Design

| Aspect | Previous Design | Corrected Design |
|--------|----------------|------------------|
| Categories count | 6 (Paths, Text Hashes, Embeddings, Node Metadata, Query Cache, Run State) | 6 (Nodes, Node Metadata, Embeddings, Text Hashes, Query Cache, Run State) |
| Path handling | Separate category with `PathCacheStore` | Part of Nodes category; `NodeType.PATH` nodes indexed by path |
| Node Metadata | Full `NodeMetadataEntry` objects | Lightweight indexes only (path→uuid, uuid→name, type→[UUIDs]) |
| Full node storage | Not explicitly stored (re-queried from Kuzu) | Cached in `NodeCacheStore` (full TaxonomyNode objects) |
| `CacheFilterStage` path check | `PathCacheStore.is_known(path)` | `NodeCacheStore.get_node_by_path(path)` |
| Path/AbsolutePath/RelativePath | Not distinguished as `NodeType` | All are `NodeType.PATH` taxonomy nodes |

---

## Cross-Category Trade-off Summary

| Category | Match Strategy | Speed Gain | Complexity Cost | Staleness Risk |
|----------|---------------|------------|-----------------|----------------|
| Nodes | UUID + path index | Very High | Medium | Low (within pipeline session) |
| Node Metadata | Text hash / string match | Very High | Low | Low (read-only indexes) |
| Embeddings | Text hash + fallback fuzzy | Very High | Medium | Content→embedding mismatch only |
| Text Hashes | Text (exact) | High | Low | None (verified on access) |
| Query Cache | Text (exact) | Medium | Low | Low (TTL-controlled) |
| Run State | N/A | Low | Low | Not applicable |
