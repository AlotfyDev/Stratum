# Gap Matrix v1.0 — Design vs Code Analysis

## Summary

| Point | Design Specification | Code Status | Verdict | Severity |
|-------|---------------------|-------------|---------|----------|
| 1 | Path as separate entity from Folder/File/Layer | All path data embedded on generic `TaxonomyNode`; no separate Folder/File/Layer node types exist | Full Gap | P1 |
| 2 | Entry point — Folder attribute, not a stage | No `is_entry_point` concept exists anywhere in the codebase | Full Gap | P1 |
| 3 | Relative vs Absolute path handling | `NodeCacheEntry` has both fields but `relative_path` never written to Kuzu; no entry point to derive from | Partial Gap | P2 |
| 4 | Path comparison — string set, NOT hash | String-based lookup used (`get_node_by_path`) but no set-based `scanned - stored` operation | Partial Gap | P2 |
| 5 | Event-driven rename cascade | `handle_rename()` updates single entry only; no event system; cascade absent | Full Gap | P2 |
| 6 | Lifecycle state — rename is structural | `LifecycleNodeState` exists in `taxonomy_diff.py` but conflated with heuristic; not on `TaxonomyNode` itself | Partial Gap | P2 |
| 7 | File/Folder/Layer as distinct node types | NodeType enum has `PATH` but no `FOLDER`/`FILE`/`LAYER`; everything is `node_type="path"`; folder vs file is `artifact_type` property | Full Gap | P1 |
| 8 | Path comparison — lifecycle-aware | No lifecycle classification of path scan results; `path_to_taxonomy` writes hardcoded `lifecycle_state: "active"` | Full Gap | P2 |
| 9 | Entry point as pipeline input config param | `root_dir` is constructor parameter, not run-time `run()` input; no entry_point concept | Full Gap | P1 |

## Detailed Analysis

### Point 1: Path as separate entity from Folder/File/Layer

**Design:** `(:Path)` is a separate node type (`NodeType.PATH`) with absolute_path, path_hash, relative_path. FileSystemNode, FolderNode, ContentNode reference it via `ASSOCIATED_WITH` graph edge instead of embedding path data as a string property. AbsolutePath and RelativePath are subtypes of Path.

**Code:** `taxonomy/core.py:34-55` — `NodeType` enum has `PATH = "path"` but no `FOLDER`, `FILE`, `CONTENT`, or `LAYER`. The `TaxonomyNode` dataclass (`core.py:89-115`) is a single generic class — no `FileSystemNode`, `FolderNode`, or `ContentNode` subclasses exist. `adapters/stages/path_to_taxonomy.py:72-105` creates nodes as `(:TaxonomyNode {node_type: "path"})` with all path properties embedded as fields on the node (source_file, path_hash, depth, is_dir, artifact_type, parent_path). The Kuzu table created at `path_to_taxonomy.py:112-129` is a single flat `TaxonomyNode` table with all path properties as columns. Folder vs file distinction is stored as `artifact_type` property ("folder_node" vs "content_node"), not as separate node labels. `RelationType.ASSOCIATED_WITH = "associated_with"` exists in the enum but is never used in the path pipeline. `taxonomy/core.py:75` confirms `HAS_PATH = "has_path"` relation exists but is unused.

**Gap description:** The design describes a two-layer graph model (Path nodes referenced by File/Folder/Layer nodes via edges). The code implements a single flat `TaxonomyNode` that embeds everything. No separation of concerns. The `NodeType.PATH` enum value exists but is used as the sole node type for all filesystem entries, not as a referenced entity.

**Required changes:**
1. Create separate node types: `FOLDER`, `FILE` (or `CONTENT`), `LAYER` in `NodeType` enum
2. Create separate node tables or labels in Kuzu for each
3. Reorganize `path_to_taxonomy` to create distinct Folder/File nodes that reference Path nodes via `HAS_PATH` or `ASSOCIATED_WITH`
4. Remove path properties from the generic `TaxonomyNode` table
5. Implement the `FileSystemNode` -> `ASSOCIATED_WITH` -> `AbsolutePath` pattern from the design

---

### Point 2: Entry point — Folder attribute, not a stage

**Design:** `is_entry_point: bool` is a data member on `FolderNode`. `StartingPointNode` (extends `FolderNode`, `depth=0`, `is_entry_point=true`) anchors all relative path calculations. It is an INPUT parameter to the pipeline config, NOT a pipeline stage.

**Code:** `taxonomy/core.py:89-103` — `TaxonomyNode` has no `is_entry_point` field and no `FolderNode` subclass to hold it. `adapters/stages/path_scan.py:30-31` — `PathScanner` takes `root_dir` (scan root) but has no entry point concept. `adapters/stages/path_to_taxonomy.py:20-43` — converter maps path artifacts to `TaxonomyNode` with no `is_entry_point` logic. `adapters/pipelines/path.py:33-43` — `PathPipeline.run()` creates payload from `self._root_dir` but doesn't accept an entry point parameter. No `StartingPointNode` concept exists anywhere.

**Gap description:** The design makes entry point a first-class concept: a specialized FolderNode that anchors relative paths. The code treats the scan root directory as an opaque string with no special status. Relative path computation depends on knowing the entry point — without it, relative paths are undefined.

**Required changes:**
1. Add `FolderNode` as a distinct node type (or equivalent) with `is_entry_point` boolean
2. Add `StartingPointNode` as a specialized concept
3. Implement entry point as pipeline input config (passed to `run()`, not constructor)
4. Use entry point to derive default relative paths during scan

---

### Point 3: Relative vs Absolute path handling

**Design:** Entry point used to derive DEFAULT relative path (relative to entry point). Other relative paths computed at query time between any two nodes using `PurePath.relative_to()`. Absolute path is canonical identity stored in `AbsolutePath` node.

**Code:** `adapters/cache/_models.py:16-17` — `NodeCacheEntry` has both `absolute_path: str | None` and `relative_path: str | None` fields. `adapters/stages/path_scan.py:16-26` — `PathArtifact` has `path_string` (always absolute from `os.scandir`) and `parent_path` but no relative_path. `adapters/stages/path_to_taxonomy.py:112-129` — Kuzu `TaxonomyNode` table has no `relative_path` or `absolute_path` columns; `source_file` stores the absolute path string. `adapters/cache/_stores/node_store.py:110-114` — `seed_from_kuzu()` reads `relative_path` from Kuzu (`row.get("relative_path")`) but column doesn't exist, so `relative_path` is always `None`. `adapters/stages/path_to_taxonomy.py:72-105` — CREATE query doesn't write relative_path to Kuzu. `taxonomy/core.py:96` — `TaxonomyNode` has `source_file` (string) but no dedicated relative/absolute path fields.

**Gap description:** The `NodeCacheEntry` model is partially aligned with the design (both absolute and relative path fields), but the pipeline never computes or writes relative paths. The Kuzu schema is missing the required columns. No entry point exists to define "relative to what." Query-time relative path computation is absent.

**Required changes:**
1. Add `relative_path` column to Kuzu `TaxonomyNode` table (or separate Path node table)
2. Implement relative path computation during scan using entry point
3. Populate `relative_path` in `path_to_taxonomy` converter
4. (Later) Implement query-time `relative_to()` between any two nodes

---

### Point 4: Path comparison — string set, NOT hash

**Design:** Compare paths using Python string set operations: `new_paths = scanned_paths - stored_paths`, `deleted_paths = stored_paths - scanned_paths`. `path_hash` is for internal indexing/lookups only, NOT for comparison.

**Code:** `adapters/cache/_stages/cache_filter.py:28-47` — `_CacheFilterUnit.process()` iterates items one by one, computing `path_hash = hashlib.sha256(path.encode()).hexdigest()` for each. It checks cache via `self._cache.nodes.get_node_by_path(path)` (string lookup) AND `self._cache.hashes.get_by_path_hash(path_hash)` (hash lookup for content change). `adapters/cache/_stores/node_store.py:34-44` — `get_node_by_path()` normalizes path string (lowercase, forward slashes) and does dict lookup — correct string-based comparison. `cache_filter.py:58-85` — `_is_cached()` uses path_hash for content comparison (`get_by_path_hash(path_hash)`) and path string for node existence — path_hash is used for cache indexing, not path identity comparison (consistent with design intent).

**Gap description:** The code uses string-based path lookup (correct per design) but operates per-item rather than as set operations. There's no `set(scanned) - set(stored)` computation that would produce new/deleted/unchanged classifications. The hash is only used for content-change detection (appropriate per design).

**Required changes:**
1. Refactor `CacheFilterStage` to compute `scanned_paths - stored_paths` using set operations
2. Return categorized paths (new, existing, unknown) instead of just "cached/uncached"
3. Keep hash-based content comparison but ensure path identity is string-only

---

### Point 5: Event-driven rename cascade

**Design:** When Folder rename → event emitted → listeners update Path → all references update automatically (children, descendants, associated nodes).

**Code:** `adapters/cache/_stores/node_store.py:79-90` — `handle_rename()` pops old path from `by_path` index, inserts new path, sets `lifecycle_state = "renamed"` on a single entry. No cascade — renaming a folder does NOT update children's paths. `adapters/cache/_stages/git_diff.py:69-73` — `GitDiffStage` drives rename detection via `git diff --find-renames` and calls `handle_rename()` for each renames. This is pull-based (git query), not event-driven (push-based). `adapters/cache/_stages/git_diff.py:69-73` handles each rename independently with no parent-child awareness.

**Gap description:** The system has rename handling (via git diff) but no event-driven architecture. Renaming a parent folder does not cascade to children. The rename mechanism is tightly coupled to git rather than being a general event system. No observer/subscribe pattern exists.

**Required changes:**
1. Implement event/observer system for structural changes
2. Make `handle_rename()` cascade to children and descendants
3. Decouple rename detection (git or otherwise) from rename propagation
4. Ensure all cached references to old paths are updated transitively

---

### Point 6: Lifecycle state — rename is structural

**Design:** The model must allow rename → re-rename without structural constraints. Rename-vs-NEW heuristic (whether to treat a path change as rename vs delete+create) is a separate concern in the strategy layer, not in the model itself.

**Code:** `adapters/stages/taxonomy_diff.py:13-19` — `LifecycleNodeState` enum has `RENAMED = "renamed"` alongside `CREATED`, `ACTIVE`, `UPDATED`, `DEPRECATED`, `DELETED`. `taxonomy_diff.py:54-55` — RENAMED is set heuristically: `if stored.get("src", "") != (node.source_file or ""): node_states[node.id] = LifecycleNodeState.RENAMED`. This is conflated with UPDATED (`name` or `description` change → UPDATED, `source_file` change → RENAMED). `adapters/cache/_stores/node_store.py:89` — `entry.lifecycle_state = "renamed"` set during handle_rename(). `adapters/cache/_models.py:18` — `NodeCacheEntry.lifecycle_state: str = "active"` is a plain string, not the enum. `taxonomy/core.py` — `TaxonomyNode` has no lifecycle state field.

**Gap description:** Lifecycle state tracking exists in two places (`taxonomy_diff.py` for taxonomy graph, `NodeCacheEntry` for cache) but neither is cleanly separated from heuristic logic. The `TaxonomyNode` model itself has no lifecycle concept. The rename-vs-NEW separation of concerns is not achieved — rename detection logic is embedded in the diff unit.

**Required changes:**
1. Add `lifecycle_state` field to `TaxonomyNode` model
2. Separate rename detection heuristic into a strategy/plugin class
3. Unify lifecycle tracking (cache + taxonomy diff) into one system
4. Support rename → re-rename without loss of state

---

### Point 7: File/Folder/Layer as distinct node types

**Design:** These are separate node types/categories, each referencing Path via `ASSOCIATED_WITH`. `FileSystemNode` is base; `ContentNode` (file) and `FolderNode` extend it; `StartingPointNode` extends `FolderNode`. Each has distinct properties and behavior.

**Code:** `taxonomy/core.py:34-55` — `NodeType` has `PATH` but no `FOLDER`, `FILE/CONTENT`, `LAYER`. `adapters/stages/path_to_taxonomy.py:72-105` — All artifacts are created as `(:TaxonomyNode {node_type: "path"})`. The only distinction is `artifact_type` property (`"folder_node"` vs `"content_node"`). No separate Kuzu node tables for different types. `taxonomy/core.py:24-31` — `DomainType` has `LAYER = "layer"` but this is a domain classification, not a node type. `taxonomy/core.py:89-115` — Single `TaxonomyNode` dataclass holds everything; no class hierarchy.

**Gap description:** The design describes a rich type hierarchy (4+ distinct node types with inheritance). The code has one generic node type with string discriminators. This is a foundational architectural difference — the type system is flat when it should be structured.

**Required changes:**
1. Add `FOLDER`, `FILE` (or `CONTENT`), `LAYER` to `NodeType` enum
2. Create separate Kuzu node tables or use node labels for each type
3. Create Python classes for `FileSystemNode`, `FolderNode`, `ContentNode`, `Layer`
4. Separate path metadata from type-specific metadata
5. Implement `ASSOCIATED_WITH` relationships between nodes

---

### Point 8: Path comparison — lifecycle-aware

**Design:** Compare scan results vs stored paths → classify as new/active/renamed/deleted based on set differences and git info. Combine scan diff with git rename detection.

**Code:** `adapters/cache/_stages/cache_filter.py` — Filters known items but does not classify lifecycle states. Output is `uncached_items` (binary cached/uncached). `adapters/cache/_stages/git_diff.py:48-74` — GitDiffStage detects `git_changes` with change types (`A`, `M`, `D`, `R`, `C`). It calls `handle_rename()` for renames but does not feed results into a lifecycle classifier. `adapters/stages/path_to_taxonomy.py:103` — All nodes written to Kuzu with hardcoded `lifecycle_state: "active"`. `adapters/stages/taxonomy_diff.py:33-103` — Lifecycle classification exists but for the taxonomy graph pipeline, not the path pipeline. The interaction: CacheFilter → GitDiff → path_to_taxonomy operates independently without lifecycle classification.

**Gap description:** No stage combines scan results with stored state to produce lifecycle-aware path classification. The git diff detects renames in isolation, the cache filter filters in isolation, and path_to_taxonomy writes everything as "active". The taxonomy_diff.py lifecycle logic only applies to the taxonomy graph pipeline (architecture nodes), not to filesystem path nodes.

**Required changes:**
1. Add lifecycle classification stage to path pipeline
2. Combine set-based path comparison (new/deleted) with git rename info
3. Replace hardcoded `lifecycle_state: "active"` with computed values
4. Ensure lifecycle states propagate to Kuzu correctly

---

### Point 9: Entry point as pipeline input config param

**Design:** `entry_point_path` is a config parameter (part of pipeline input), not a property of the pipeline class. Passed to `run()` at invocation time, not bound at construction time.

**Code:** `adapters/pipelines/path.py:14-31` — `PathPipeline.__init__()` takes `root_dir: str` as a constructor parameter. `adapters/pipelines/path.py:33-43` — `run()` creates payload internally from `self._root_dir`, then merges any `input_data`. `adapters/pipeline.py:25-31` — `Pipeline` ABC defines `run(self, input_data: Any, /) -> Any` accepting input at run time. `adapters/pipelines/content.py:51-67` — `IngestionPipeline.run()` accepts `items` or `source` as parameters, consistent with run-time input pattern. No entry_point concept exists anywhere.

**Gap description:** The `PathPipeline` bakes `root_dir` into construction time, violating the design intent that entry point be a run-time input parameter. The base `Pipeline` ABC supports run-time input, but `PathPipeline` doesn't leverage it for the scan root. Other pipelines (content, taxonomy) are designed to accept their main input at `run()` time.

**Required changes:**
1. Remove `root_dir` from `PathPipeline.__init__()`
2. Add `entry_point_path` (or `scan_root`) as a parameter to `PathPipeline.run()`
3. Make `PathScanner` accept root at scan time, not construction time
4. Define entry point config schema in payload_schemas.py
