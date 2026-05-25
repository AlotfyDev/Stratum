# Stage Handoff Data Schemas (Payload Contracts)

**Spec ID:** P-13
**Status:** Draft
**Date:** 2026-05-21

## 1. Rationale

Each pipeline stage receives a `payload: dict` and returns a (mutated) `payload: dict`. There is no explicit type checking between stages — a stage that expects `items` will silently get `None` if a previous stage used a different key. This spec documents every key that stages set, consume, or pass through, so that:

1. Contract violations are caught during code review instead of at runtime.
2. New stages can be written against a known schema.
3. Static analysis (TypedDict, Pydantic, or similar) can be introduced later.

## 2. Conventions

- `payload` is `dict[str, Any]`. Stages mutate it in place and return it.
- Keys prefixed with `git_` are managed exclusively by `GitCommitGate` / `GitDiffStage`.
- Keys prefixed with `cache_` are managed exclusively by `CacheFilterStage`.
- Keys prefixed with `path_` are managed exclusively by `PathScanStage` / `PathToTaxonomyStage`.
- Keys prefixed with `taxonomy_` are managed by taxonomy pipeline stages.
- Downstream stages MUST treat unknown keys as pass-through (never delete them).
- A stage MUST NOT delete a key it does not own.
- A stage MUST NOT assume a key exists unless it is documented as **Required**.
- List/dict values whose type is given as a fully-qualified class reference (e.g. `PathArtifact`) imply duck-typed structural compatibility, not necessarily the exact class.

## 3. Global Keys (set by pipeline entry points, consumed by any downstream)

### 3.1 `source` — `str` | `TaxonomyGraph`
- **Set By:** `IngestionPipeline.run()` (content pipeline), `PathPipeline.run()` (path pipeline), `TaxonomyIngestionPipeline.run()` (taxonomy pipeline)
- **Consumed By:** `_LoaderStage`, `_TaxonomyLoadStage`, `PathPipeline`
- **Description:** For content/path pipelines: the root directory path being ingested. For taxonomy pipeline: the `TaxonomyGraph` object to persist.
- **Optional:** No (pipeline entry always sets it)

### 3.2 `items` — `list[dict]`
- **Set By:** `IngestionPipeline.run()` (initial seed), `_LoaderStage`, `_TaxonomyLoadStage`
- **Consumed By:** `CacheFilterStage` (fallback when `path_artifacts` absent), `_ParseAndCollectStage`, `_EmbedStage` (fallback when `artifacts` absent), `_GraphStorageStage` (fallback when `artifacts` absent), `_VectorIndexStage` (fallback when `artifacts` absent), `_TaxonomyNodeInsertUnit`
- **Description:** List of loaded document or taxonomy-node dicts. Each item must contain at minimum `"id"` and `"text"` for content pipelines, or `"uuid"`, `"name"`, `"description"`, `"node_type"`, `"domain"`, `"status"` for taxonomy pipelines.
- **Optional:** Yes (path pipeline never sets `items`)

### 3.3 `artifacts` — `list[ParsedContent]`
- **Set By:** `_ParseAndCollectStage`
- **Consumed By:** `_EmbedStage`, `_GraphStorageStage`, `_VectorIndexStage`
- **Description:** Parsed content artifacts produced by `ParserRouter` + `ParsedContentCollector`. Each artifact has `.content`, `.artifact_type`, `.metadata`, `.line_span`, `.parser_name`.
- **Optional:** Yes (absent when no parser is configured)

### 3.4 `embeddings` — `np.ndarray`
- **Set By:** `_EmbedStage`
- **Consumed By:** `_GraphStorageStage`, `_VectorIndexStage`, `_TaxonomyNodeInsertUnit`
- **Description:** Float32 embedding vectors, shape `(N, D)` where `N` is the number of items/artifacts and `D` is the embedder dimension.
- **Optional:** Yes (empty array `(0, D)` when no texts)

## 4. Stage-Owned Keys

### 4.1 Cache Stage Keys

#### `uncached_items` — `list[dict]`
- **Set By:** `CacheFilterStage`
- **Consumed By:** downstream stages (implicitly via pipeline stages that read `items`/`artifacts`)
- **Description:** Subset of input items/artifacts that were not found in cache. Each item may have `content_hash` and `path_hash` injected.
- **Optional:** No (always set)

#### `cache_hits` — `int`
- **Set By:** `CacheFilterStage`
- **Consumed By:** none (observability)
- **Description:** Count of items that matched the cache and were excluded from `uncached_items`.
- **Optional:** No

#### `cache_filter_mode` — `str`
- **Set By:** `CacheFilterStage`
- **Consumed By:** none (observability)
- **Description:** The `filter_mode` passed to `CacheFilterStage` constructor (`"all"`, `"nodes"`, `"hashes"`, or `"embeddings"`).
- **Optional:** No

#### `cache_hits_total` — `int`
- **Set By:** `GitCommitGate` (incremented)
- **Consumed By:** none (observability)
- **Description:** Cumulative count of pipeline runs skipped because HEAD commit has not changed. Incremented on each successive skip.
- **Optional:** Yes (absent until first git gate skip)

### 4.2 Git Stage Keys

#### `git_availability` — `str`
- **Set By:** `GitCommitGate`
- **Consumed By:** none (observability)
- **Description:** Result of `GitDetector.check()` — one of `"unavailable"`, `"cli_available"`, or any value from `GitAvailability` enum.
- **Optional:** No (always set)

#### `git_mode` — `str`
- **Set By:** `GitCommitGate`
- **Consumed By:** none (observability)
- **Description:** Selected git integration mode — `"off"`, `"commit_gate"`, `"diff"`, or `"full"`.
- **Optional:** No (always set)

#### `git_skip_pipeline` — `bool`
- **Set By:** `GitCommitGate`
- **Consumed By:** `GitDiffStage`, `is_pipeline_skippable()` utility, pipeline orchestration
- **Description:** When `True`, downstream stages SHOULD short-circuit (return payload unchanged). Set to `True` when HEAD commit matches the last known commit; `False` otherwise.
- **Optional:** No (always set)

#### `git_commit` — `str`
- **Set By:** `GitCommitGate`
- **Consumed By:** none (observability)
- **Description:** Current HEAD commit SHA (hex string). Only set when `git_mode` is `"commit_gate"`, `"diff"`, or `"full"` and a commit was detected.
- **Optional:** Yes (absent when git is unavailable or mode is `"off"`)

#### `git_changes` — `list[dict]`
- **Set By:** `GitDiffStage`
- **Consumed By:** none currently (future: incremental path filtering)
- **Description:** List of `GitChange` dicts with keys `change_type`, `path`, `old_path`, `similarity`. Each dict is `dataclasses.asdict()` of a `GitChange` dataclass.
- **Optional:** Yes (absent when `git_skip_pipeline` is True or git CLI unavailable)

### 4.3 Path Stage Keys

#### `path_artifacts` — `list[PathArtifact]`
- **Set By:** `PathScanStage`
- **Consumed By:** `CacheFilterStage` (fallback input), `PathToTaxonomyStage`
- **Description:** List of `PathArtifact` dataclass instances (or structurally compatible dicts) produced by filesystem scan.
- **Optional:** No (always set by `PathScanStage`)

#### `path_count` — `int`
- **Set By:** `PathScanStage`
- **Consumed By:** `PathPipeline.run()` return value
- **Description:** Number of path artifacts found during scan (equals `len(path_artifacts)`).
- **Optional:** No (always set)

#### `path_taxonomy_metrics` — `dict[str, int]`
- **Set By:** `PathToTaxonomyStage`
- **Consumed By:** `PathPipeline.run()` return value
- **Description:** Result of `write_to_kuzu()`. Contains keys `"created"` and `"updated"` (counts of graph nodes inserted vs. skipped-as-duplicate).
- **Optional:** No (always set)

#### `path_nodes_count` — `int`
- **Set By:** `PathToTaxonomyStage`
- **Consumed By:** `PathPipeline.run()` return value
- **Description:** Number of `TaxonomyNode` objects produced from path artifacts (equals `len(nodes)` after conversion).
- **Optional:** No (always set)

### 4.4 Taxonomy Stage Keys

#### `taxonomy_graph` — `TaxonomyGraph`
- **Set By:** `_TaxonomyLoadStage`
- **Consumed By:** `_TaxonomyDiffUnit`, `_EnumPopulateUnit`, `_TaxonomyNodeInsertUnit`, `_ClassifyUnit`, `_TaxonomyEdgeUnit`
- **Description:** The full `TaxonomyGraph` object loaded from source (either built via `build_fn` or passed directly as `source`).
- **Optional:** Yes (absent outside taxonomy pipeline)

#### `node_lifecycle_states` — `dict[UUID, LifecycleNodeState]`
- **Set By:** `_TaxonomyDiffStage`
- **Consumed By:** `_ClassifyUnit`, `_TaxonomyEdgeUnit`
- **Description:** Mapping from node UUID to lifecycle state (`"created"`, `"active"`, `"updated"`, `"renamed"`, `"deprecated"`, `"deleted"`). Only present in incremental mode.
- **Optional:** Yes (absent in `"recreate"` mode or outside taxonomy pipeline)

#### `edge_lifecycle_states` — `dict[tuple[UUID, UUID, str], LifecycleEdgeState]`
- **Set By:** `_TaxonomyDiffStage`
- **Consumed By:** `_ClassifyUnit`, `_TaxonomyEdgeUnit`
- **Description:** Mapping from `(source_id, target_id, relation_type)` to edge lifecycle state (`"created"`, `"active"`, `"superseded"`, `"deleted"`). Only present in incremental mode.
- **Optional:** Yes (absent in `"recreate"` mode or outside taxonomy pipeline)

#### `schema_created` — `bool`
- **Set By:** `_TaxonomySchemaUnit`
- **Consumed By:** none (observability)
- **Description:** Set to `True` after dropping and recreating all Kuzu tables. Only present in `"recreate"` mode.
- **Optional:** Yes (absent in incremental mode)

#### `enum_counts` — `dict[str, int]`
- **Set By:** `_EnumPopulateUnit`
- **Consumed By:** `TaxonomyIngestionPipeline.run()` return value
- **Description:** Counts of enum values per enum table (`NodeType`, `DomainType`, `Status`, `RelationType`).
- **Optional:** Yes (absent outside taxonomy pipeline)

#### `nodes_inserted` — `int`
- **Set By:** `_TaxonomyNodeInsertUnit`
- **Consumed By:** `TaxonomyIngestionPipeline.run()` return value
- **Description:** Number of new TaxonomyNode rows inserted into Kuzu.
- **Optional:** No (always set when `_TaxonomyNodeInsertUnit` runs)

#### `nodes_updated` — `int`
- **Set By:** `_TaxonomyNodeInsertUnit`
- **Consumed By:** `TaxonomyIngestionPipeline.run()` return value
- **Description:** Number of existing TaxonomyNode rows updated in Kuzu.
- **Optional:** No (always set when `_TaxonomyNodeInsertUnit` runs)

#### `new_node_ids` — `list[int]`
- **Set By:** `_TaxonomyNodeInsertUnit`
- **Consumed By:** none currently
- **Description:** Integer IDs of newly inserted nodes (the `id` field from the `items` list). Useful for downstream indexing.
- **Optional:** Yes (empty list when all nodes already exist)

#### `classifications_created` — `int`
- **Set By:** `_ClassifyUnit`
- **Consumed By:** none (observability)
- **Description:** Number of `has_node_type`, `has_domain`, `has_status` relationships created (3 per classified node, minus deletions and skips).
- **Optional:** No (always set when `_ClassifyUnit` runs)

#### `edges_inserted` — `int`
- **Set By:** `_TaxonomyEdgeUnit`
- **Consumed By:** `TaxonomyIngestionPipeline.run()` return value
- **Description:** Number of edges inserted (or re-inserted after supersede) into Kuzu.
- **Optional:** No (always set when `_TaxonomyEdgeUnit` runs)

### 4.5 Query Pipeline Keys

#### `query` — `str`
- **Set By:** external caller (before stage execution)
- **Consumed By:** `_QueryEmbedUnit`
- **Description:** Raw query text string to embed and search.
- **Optional:** No (required for query pipeline)

#### `k` — `int`
- **Set By:** external caller (before stage execution)
- **Consumed By:** `_VectorSearchUnit`
- **Description:** Number of nearest neighbors to retrieve.
- **Optional:** No (required for query pipeline)

#### `query_embedding` — `np.ndarray`
- **Set By:** `_QueryEmbedUnit`
- **Consumed By:** `_VectorSearchUnit`
- **Description:** Float32 embedding vector of shape `(D,)` for the query text.
- **Optional:** No (always set by `_QueryEmbedUnit`)

#### `table_name` — `str`
- **Set By:** external caller (before stage execution)
- **Consumed By:** `_GraphRetrievalUnit`
- **Description:** Name of the Kuzu node table to query for full result rows.
- **Optional:** No (required for graph retrieval)

#### `search_ids` — `list[int]`
- **Set By:** `_VectorSearchUnit`
- **Consumed By:** `_GraphRetrievalUnit`
- **Description:** Integer IDs of top-k nearest neighbors from vector search.
- **Optional:** No (always set by `_VectorSearchUnit`)

#### `distances` — `list[float]`
- **Set By:** `_VectorSearchUnit`
- **Consumed By:** none (returned to caller)
- **Description:** Cosine/Euclidean distances corresponding to each ID in `search_ids`.
- **Optional:** No (always set by `_VectorSearchUnit`)

#### `results` — `list[dict]`
- **Set By:** `_GraphRetrievalUnit`
- **Consumed By:** external caller
- **Description:** Full node rows retrieved from Kuzu for each `search_ids` entry.
- **Optional:** No (always set by `_GraphRetrievalUnit`)

## 5. Item-Level Keys (per-dict within `items` or `uncached_items`)

These keys are injected onto individual item dicts (not top-level payload keys).

| Key | Type | Set By | Description |
|-----|------|--------|-------------|
| `content_hash` | `str` | `CacheFilterStage` | SHA256 hex digest of item content (only on uncached items with non-empty content) |
| `path_hash` | `str` | `CacheFilterStage` | SHA256 hex digest of item path (only on uncached items with non-empty path) |

Item dicts set by `DiskFileLoader` or `DirectoryLoader` always contain: `id`, `text`, `label`, `path` (or `properties.path`), `ext`, `content`, `raw`, `properties`.

Item dicts set by `TaxonomyLoader` always contain: `id`, `uuid`, `name`, `description`, `text`, `label`, `source_file`, `node_type`, `domain`, `status`, `properties`.

## 6. Key Table

| Key | Type | Set By | Consumed By | Optional |
|-----|------|--------|-------------|----------|
| `source` | `str` / `TaxonomyGraph` | Pipeline entry | `_LoaderStage`, `_TaxonomyLoadStage` | No |
| `items` | `list[dict]` | Pipeline entry / `_LoaderStage` / `_TaxonomyLoadStage` | many stages | Yes |
| `artifacts` | `list[ParsedContent]` | `_ParseAndCollectStage` | `_EmbedStage`, `_GraphStorageStage`, `_VectorIndexStage` | Yes |
| `embeddings` | `np.ndarray` | `_EmbedStage` | `_GraphStorageStage`, `_VectorIndexStage`, `_TaxonomyNodeInsertUnit` | Yes |
| `uncached_items` | `list[dict]` | `CacheFilterStage` | (indirect) | No |
| `cache_hits` | `int` | `CacheFilterStage` | — | No |
| `cache_filter_mode` | `str` | `CacheFilterStage` | — | No |
| `cache_hits_total` | `int` | `GitCommitGate` | — | Yes |
| `git_availability` | `str` | `GitCommitGate` | — | No |
| `git_mode` | `str` | `GitCommitGate` | — | No |
| `git_skip_pipeline` | `bool` | `GitCommitGate` | `GitDiffStage`, orchestration | No |
| `git_commit` | `str` | `GitCommitGate` | — | Yes |
| `git_changes` | `list[dict]` | `GitDiffStage` | — | Yes |
| `path_artifacts` | `list[PathArtifact]` | `PathScanStage` | `CacheFilterStage`, `PathToTaxonomyStage` | No |
| `path_count` | `int` | `PathScanStage` | `PathPipeline` | No |
| `path_taxonomy_metrics` | `dict[str, int]` | `PathToTaxonomyStage` | `PathPipeline` | No |
| `path_nodes_count` | `int` | `PathToTaxonomyStage` | `PathPipeline` | No |
| `taxonomy_graph` | `TaxonomyGraph` | `_TaxonomyLoadStage` | `_TaxonomyDiffUnit`, `_EnumPopulateUnit`, `_TaxonomyNodeInsertUnit`, `_ClassifyUnit`, `_TaxonomyEdgeUnit` | Yes |
| `node_lifecycle_states` | `dict[UUID, LifecycleNodeState]` | `_TaxonomyDiffStage` | `_ClassifyUnit`, `_TaxonomyEdgeUnit` | Yes |
| `edge_lifecycle_states` | `dict[tuple, LifecycleEdgeState]` | `_TaxonomyDiffStage` | `_TaxonomyEdgeUnit` | Yes |
| `schema_created` | `bool` | `_TaxonomySchemaUnit` | — | Yes |
| `enum_counts` | `dict[str, int]` | `_EnumPopulateUnit` | `TaxonomyIngestionPipeline` | Yes |
| `nodes_inserted` | `int` | `_TaxonomyNodeInsertUnit` | `TaxonomyIngestionPipeline` | No |
| `nodes_updated` | `int` | `_TaxonomyNodeInsertUnit` | `TaxonomyIngestionPipeline` | No |
| `new_node_ids` | `list[int]` | `_TaxonomyNodeInsertUnit` | — | Yes |
| `classifications_created` | `int` | `_ClassifyUnit` | — | No |
| `edges_inserted` | `int` | `_TaxonomyEdgeUnit` | `TaxonomyIngestionPipeline` | No |
| `query` | `str` | external caller | `_QueryEmbedUnit` | No |
| `k` | `int` | external caller | `_VectorSearchUnit` | No |
| `query_embedding` | `np.ndarray` | `_QueryEmbedUnit` | `_VectorSearchUnit` | No |
| `table_name` | `str` | external caller | `_GraphRetrievalUnit` | No |
| `search_ids` | `list[int]` | `_VectorSearchUnit` | `_GraphRetrievalUnit` | No |
| `distances` | `list[float]` | `_VectorSearchUnit` | — | No |
| `results` | `list[dict]` | `_GraphRetrievalUnit` | — | No |

## 7. Pipeline Flow Diagrams

### 7.1 Content Pipeline (IngestionPipeline)

```
run() ──► CacheFilterStage ──► _LoaderStage ──► _ParseAndCollectStage ──► _EmbedStage ──► _GraphStorageStage ──► _VectorIndexStage
           sets: uncached_items   sets: items      sets: artifacts         sets: embeddings
               cache_hits         (consumes:        (consumes: items)
           cache_filter_mode       source)
```

### 7.2 Taxonomy Pipeline (TaxonomyIngestionPipeline)

```
run() ──► CacheFilterStage ──► _TaxonomyLoadStage ──► _EmbedStage ──► [_TaxonomyDiffStage] ──► _TaxonomyGraphStorageStage ──► _VectorIndexStage
                                sets: items               sets: embeddings  sets: node_lifecycle_states  (multiple sub-units)
                                     taxonomy_graph                            edge_lifecycle_states
```

`_TaxonomyGraphStorageStage` contains (in order):
- `_TaxonomySchemaUnit` → sets `schema_created`
- `_EnumPopulateUnit` → sets `enum_counts`
- `_TaxonomyNodeInsertUnit` → sets `nodes_inserted`, `nodes_updated`, `new_node_ids`
- `_ClassifyUnit` → sets `classifications_created`
- `_TaxonomyEdgeUnit` → sets `edges_inserted`

### 7.3 Path Pipeline (PathPipeline)

```
run() ──► CacheFilterStage ──► PathScanStage ──► PathToTaxonomyStage
           sets: uncached_items   sets: path_artifacts   sets: path_taxonomy_metrics
               cache_hits              path_count              path_nodes_count
           cache_filter_mode
```

### 7.4 Query Pipeline (not a Pipeline subclass — standalone stages)

```
[_QueryEmbedStage] ──► [_VectorSearchStage] ──► [_GraphRetrievalStage]
   consumes: query        consumes: query_embedding   consumes: search_ids, table_name
   sets: query_embedding  sets: search_ids, distances   sets: results
```

## 8. Contract Enforcement

### 8.1 Current State: Convention-Only

Payload contracts are currently enforced only by convention and code review. There is no runtime validation.

### 8.2 Proposed: TypedDict Schemas (`payload_schemas.py`)

Create a module `adapters/payload_schemas.py` with `TypedDict` classes that document each stage's expected input and guaranteed output:

```python
from __future__ import annotations
from typing import Any, TypedDict
import numpy as np
from uuid import UUID


class CacheFilterOutput(TypedDict, total=False):
    uncached_items: list[dict]
    cache_hits: int
    cache_filter_mode: str


class GitGateOutput(TypedDict, total=False):
    git_availability: str
    git_mode: str
    git_skip_pipeline: bool
    git_commit: str
    cache_hits_total: int


class GitDiffOutput(TypedDict, total=False):
    git_changes: list[dict]


class PathScanOutput(TypedDict, total=False):
    path_artifacts: list[Any]
    path_count: int


class PathToTaxonomyOutput(TypedDict, total=False):
    path_taxonomy_metrics: dict[str, int]
    path_nodes_count: int


class TaxonomyDiffOutput(TypedDict, total=False):
    node_lifecycle_states: dict[UUID, Any]
    edge_lifecycle_states: dict[tuple, Any]


class TaxonomyGraphStorageOutput(TypedDict, total=False):
    schema_created: bool
    enum_counts: dict[str, int]
    nodes_inserted: int
    nodes_updated: int
    new_node_ids: list[int]
    classifications_created: int
    edges_inserted: int
```

### 8.3 Recommended Enforcement Strategy

| Phase | Mechanism | When |
|-------|-----------|------|
| **Phase 1** (now) | Convention + code review | Manual |
| **Phase 2** | `TypedDict` schemas + `typeguard` validation in debug mode | Per stage in `execute()` |
| **Phase 3** | Pydantic models with `model_validator` for cross-key invariants | Optional strict mode |

### 8.4 Invariant Checks

| Invariant | Check | Enforced In |
|-----------|-------|-------------|
| `len(uncached_items) + cache_hits == len(input_items)` | Arithmetic | Code review |
| `git_skip_pipeline == True` ⇒ downstream stages short-circuit | Conditional | Code review |
| `artifacts` present ⇒ `embeddings.shape[0] == len(artifacts)` | Shape match | Code review |
| `items` present ∧ `artifacts` absent ⇒ `embeddings.shape[0] == len(items)` | Shape match | Code review |
| `nodes_inserted + nodes_updated` ≤ `len(items)` | Bounds | Code review |
| Cache-only keys never set by non-cache stage | Ownership | Code review |
