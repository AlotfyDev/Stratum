# Stratum — Orchestrator State Handoff (Adapters Pipeline)

## Metadata

| Field | Value |
|-------|-------|
| Report Version | `v7.0_adapters` |
| Date | `2026-05-22` |
| Context Window | `Adapters Pipeline Session — Full P0/P1/P2 Closed + All 5 Gap Phases + Cache→DB Sync + Bi-Directional Query` |
| Project | Stratum — File System Layered Graph |
| Repo Root | `D:\Agent_Skills\GitNexus\gitnexus\docs\File_System_Layered_Graph` |
| Previous Report | `adapters/.project_management/Orchestrator_State_Handoffs/handoff_v6.3_adapters.md` |
| Task Agenda CSV | `Orchestrator_State_Handoffs/agenda_v6.0_adapters.csv` |

---

## 1. Context Snapshot

### 1.1 Pipeline Metrics

| Metric | Value |
|--------|-------|
| Taxonomy nodes | 188 (UUID STRING PK — stable across runs) |
| Taxonomy edges | 328 (19 rel tables) |
| Content artifacts (tested) | Stratum .md files through IngestionPipeline |
| Embedding dimension | 384 (float32, e5-small ONNX CPU) — now configurable via `EmbeddingModelConfig` |
| Kuzu mode | embedded LPG (v0.11.3), two independent DBs |
| FAISS mode | IndexIDMap(IndexFlatIP), two independent indexes |
| Pipeline ABCs | 46 lines (unchanged) |
| Stage files | 12 (`adapters/stages/` — 9 original + path_scan + path_to_taxonomy + embed) |
| Pipeline files | 4 (`adapters/pipelines/` — content.py, taxonomy.py, path.py, query.py) |
| Cache stores | 6 (`adapters/cache/_stores/` — node, hash, embedding, metadata, query, run_state) |
| Cache stages | 3 (`adapters/cache/_stages/` — cache_filter, git_gate, git_diff) + cached_embedding |
| Parser files | 7 (`adapters/parsers/` — markdown, code/python, diagram/plantuml, diagram/dot, generic/raw, pdf/docling, router) |
| Spec documents | 19 (9 original + 10 cache model) |
| `embedding_config.py` | New — removes hardcoded model_name/dimension constants |
| `payload_schemas.py` | New — TypedDict stage schemas + invariant check registry |
| Cache Model spec-vs-code layers fixed | 4 (L0 Data Models, L1 Stores, L2 Persistence, L3 Validation) |
| Design-vs-Code gap phases completed | 5 (Pt4, Pt1+Pt7+Pt6, Pt2+Pt9, Pt3, Pt8+Pt5) |
| New Kuzu tables | 4 (Path, Folder, File, Layer) + 3 HAS_PATH rel tables |
| Entry point concept | Migrated from constructor param to run-time `entry_point_path` input |
| Relative path computation | Now computed during scan via `os.path.relpath(abs, entry_point)` |
| Lifecycle state propagation | `cache_classification` from CacheFilterStage drives `lifecycle_state` instead of hardcoded "active" |
| Rename cascade | `cascade_rename()` updates children when folder is renamed |
| Integration tests | 218 passing (up from 46 at P-22 inception) |
| Python parser strategies | 8 (Docstring, Import, Class, Function, Assignment, Pattern, Symbol, ControlFlow) |
| Pipeline error recovery | RecoveryPolicy with RETRY/SKIP_STAGE/ABORT/ABORT_CLEANUP + backoff |
| Bi-directional query | BiDirectionalQuery — content_for_taxonomy, taxonomy_for_content, full_path_context, discover_content_tables |
| File→Content deletion cascade | Auto-cascade File→lifecycle_state=deleted → Content nodes marked + FAISS removal |
| QueryCache model isolation | `model_name` in cache key — zero stale results across model switches |
| TaxonomyNode shared schema | 17-column shared constant between taxonomy + path pipelines |
| Path hash normalization | Consistent normalization across PathScanner + CacheFilter + Kuzu |
| Cache→DB sync status | **✅ All P0/P1 closed**: flush_renames to Kuzu, NodeCacheStore + NodeMetadataCacheStore checkpointed |
| Adapter Pattern status | **✅ Closed**: KuzuGraphAdapter + FaissVectorIndexAdapter inherit from ABCs; CacheManager typed `GraphDBAdapter | None` |

### 1.2 Adapters Directory Layout (Updated)

```
adapters/
├── __init__.py                    # Public exports
├── interfaces.py                  # EmbeddingAdapter, GraphDBAdapter, VectorIndexAdapter (ABCs + update_node/remove)
├── embedding.py                   # ONNXEmbeddingAdapter — uses EmbeddingModelConfig
├── embedding_config.py            # EmbeddingModelConfig dataclass (NEW — Gap 3 fix)
├── graph.py                       # KuzuGraphAdapter → Kuzu v0.11.3 embedded LPG (has update_node)
├── vector_index.py                # FaissVectorIndexAdapter → FAISS IndexIDMap(IndexFlatIP) (has remove)
├── pipeline.py                    # ABCs only: ProcessingUnit, Stage, Pipeline, Loader (46 lines)
├── factory.py                     # AdapterFactory — DI-ready creation (uses EmbeddingModelConfig)
├── taxonomy_ingestion.py          # Cleaned — no deprecated code
├── payload_schemas.py             # NEW — TypedDict stage schemas + invariant check registry (Layer 3)
├── cache/                         # Cache module (7 stores + manager + 3 stages + detector)
│   ├── _manager.py                # CacheManager orchestrator + CacheConfig (C-03, VERSION + L2 persistence)
│   ├── _detector.py               # GitDetector — detects git availability (G-01)
│   ├── _models.py                 # Data models — NodeCacheEntry, HashCacheEntry, RunStateEntry (L0 updates)
│   ├── _stores/
│   │   ├── __init__.py
│   │   ├── node_store.py          # NodeCacheStore — by_path/by_type indexes, LRU eviction (C-01, by_path guard, handle_rename)
│   │   ├── hash_store.py          # HashCacheStore — content hash lookup (C-01, now persisted L2)
│   │   ├── embedding_store.py     # EmbeddingCacheStore — cached embeddings (C-01, LRU confirmed)
│   │   ├── metadata_store.py      # NodeMetadataCacheStore — metadata API (C-02)
│   │   ├── query_store.py         # QueryCacheStore — query result cache (C-02, now persisted L2)
│   │   └── run_state_store.py     # RunStateStore — persistence + metadata (C-02, G-01 wiring)
│   └── _stages/
│       ├── __init__.py
│       ├── cache_filter.py        # CacheFilterStage — filters known paths/hashes (C-04)
│       ├── cached_embedding.py    # CachedEmbeddingAdapter — wraps embedding + cache (C-05)
│       ├── git_gate.py            # GitCommitGate — skip when HEAD unchanged (G-02)
│       └── git_diff.py            # GitDiffStage — diff --name-status parsing (G-03)
├── stages/                        # 12 modular stage files
│   ├── load.py                    # DiskFileLoader, DirectoryLoader stages
│   ├── parse.py                   # ParseStage (wraps parser ABCs)
│   ├── embed.py                   # EmbedUnit — embeds text with empty-text guard
│   ├── graph_storage.py           # GraphStorageUnit — UPSERT + lifecycle_state column (LC-01/LC-02)
│   ├── vector_index.py            # VectorIndexUnit — remove() before add() for idempotence (LC-03)
│   ├── taxonomy_load.py           # TaxonomyLoader as Stage
│   ├── taxonomy_graph_storage.py  # Taxonomy Graph Storage — UUID PK, MERGE enums, lifecycle-aware classify/edge (LS-03/05/06/07)
│   ├── taxonomy_diff.py           # _TaxonomyDiffStage — diffs in-memory vs stored DB (LS-04, Gap 2 fix)
│   ├── query.py                   # QueryStage — Cypher + semantic search
│   ├── path_scan.py               # PathScanStage — filesystem scanning for path pipeline
│   ├── path_to_taxonomy.py        # PathToTaxonomyStage — maps AbsolutePath to TaxonomyNode (Gap 1a fix)
│   └── __init__.py
├── pipelines/                     # 4 pipeline files
│   ├── content.py                 # IngestionPipeline — mode="recreate|incremental" (LC-04)
│   ├── taxonomy.py                # TaxonomyIngestionPipeline — _TaxonomyDiffStage + mode (LS-08)
│   ├── path.py                    # PathPipeline — PathScanStage → CacheFilterStage → PathToTaxonomyStage (Gap 1b fix)
│   └── query.py                   # SemanticPipeline — combined search
├── parsers/                       # 7 parser files (4 categories + router)
│   ├── __init__.py
│   ├── markdown.py                # MarkdownStructuredParser — prose, code, diagram, table blocks
│   ├── router.py                  # ParserRouter — route by extension
│   ├── code/
│   │   ├── __init__.py
│   │   └── python.py              # PythonParser template w/ hooks (P-03)
│   ├── diagram/
│   │   ├── __init__.py
│   │   ├── plantuml.py            # PlantUmlParser (P-04)
│   │   └── dot.py                 # DotParser — Graphviz .dot (NEW)
│   ├── generic/
│   │   ├── __init__.py
│   │   └── raw.py                 # GenericParser fallback — raw text as-is (P-06)
│   └── pdf/
│       ├── __init__.py
│       └── docling.py             # DoclingPDFParser stub (P-05)
│   ├── queries/                    # Query interface files (NEW — P-17)
│   │   ├── __init__.py
│   │   └── bidirectional.py       # BiDirectionalQuery — taxonomy↔content bridge via (:Path) node
└── .project_management/
    ├── Specs/
    │   ├── 00_parser_design_spec.md
    │   ├── 01_router_collector_spec.md
    │   ├── 02_adapter_providers_spec.md
    │   ├── 03_loader_pipeline_spec.md
    │   ├── 04_taxonomy_ingestion_pipeline_overview_spec.md
    │   ├── 05_taxonomy_loader_spec.md
    │   ├── 06_taxonomy_graph_storage_spec.md
    │   ├── 07_taxonomy_embedding_and_indexing_spec.md
    │   ├── 08_taxonomy_migration_plan_spec.md
    │   └── Cache_Model/
    │       ├── 01_cache_data_categories_spec.md
    │       ├── 02_cache_architecture_and_api_spec.md
    │       ├── 03_cache_lifecycle_and_persistence_spec.md
    │       ├── 04_path_as_nodetype_analysis.md
    │       ├── 05_git_integration_analysis.md
    │       ├── 06_path_node_implementation_spec.md
    │       ├── 07_dot_parser_library_comparison.md
    │       ├── 08_path_parser_design.md
    │       ├── 09_cross_pipeline_connectors.md
    │       └── 10_payload_contracts_spec.md (P-13)
    └── Orchestrator_State_Handoffs/
        ├── handoff_v5.0_adapters.md  ← Previous version
        ├── handoff_v6.0_adapters.md  ← This file
        └── agenda_v4.0_adapters.csv  ← Task agenda (needs update)
```

---

## 2. Completed This Session — Lifecycle State (Taxonomy Pipeline)

| # | Task | Files | Status |
|---|------|-------|--------|
| LS-01 | `update_node()` + `remove()` added to GraphDBAdapter + VectorIndexAdapter ABCs | `adapters/interfaces.py` | ✅ |
| LS-02 | KuzuGraphAdapter.update_node() + FaissVectorIndexAdapter.remove() implemented | `adapters/graph.py:57-61`, `adapters/vector_index.py:25-28` | ✅ |
| LS-03 | TaxonomyNode PK changed from INT64 sequential to UUID STRING | `adapters/stages/taxonomy_graph_storage.py:33-41` | ✅ |
| LS-04 | `_TaxonomyDiffStage` — diffs in-memory TaxonomyGraph vs stored Kuzu DB for LifecycleNodeState/LifecycleEdgeState | `adapters/stages/taxonomy_diff.py` (111 lines, new file) | ✅ |
| LS-05 | `_EnumPopulateUnit` uses MERGE by name instead of CREATE + sequential IDs | `adapters/stages/taxonomy_graph_storage.py:66-70` | ✅ |
| LS-06 | `_ClassifyUnit` lifecycle-aware — only processes CREATED/UPDATED; deletes rels for DELETED | `adapters/stages/taxonomy_graph_storage.py:144-200` | ✅ |
| LS-07 | `_TaxonomyEdgeUnit` lifecycle-aware — checks states before creating/deleting edges | `adapters/stages/taxonomy_graph_storage.py:203-248` | ✅ |
| LS-08 | `TaxonomyIngestionPipeline` integrates `_TaxonomyDiffStage` with `mode` | `adapters/pipelines/taxonomy.py:35-38` | ✅ |
| LS-09 | Smoke test passed — both modes verified, UUID PK stable, no duplicate edges | Verified in session | ✅ |

## 3. Completed This Session — Lifecycle State (Content Pipeline)

| # | Task | Files | Status |
|---|------|-------|--------|
| LC-01 | `lifecycle_state: STRING` column added to per-artifact-type content tables | `adapters/stages/graph_storage.py:44,71,93,111,119` | ✅ |
| LC-02 | UPSERT pattern (check → update/create) in `_GraphStorageUnit` | `adapters/stages/graph_storage.py:61-81,102-120` | ✅ |
| LC-03 | `_VectorIndexUnit` calls `remove()` before `add()` for idempotent FAISS | `adapters/stages/vector_index.py:28-29` | ✅ |
| LC-04 | `mode: Literal["recreate", "incremental"]` added to `IngestionPipeline` | `adapters/pipelines/content.py:26` | ✅ |
| LC-05 | Smoke test passed — first run, incremental re-run, recreate mode verified | Verified in session | ✅ |

---

## 4. Completed This Session — Cache & Git Integration

| # | Task | Files | Est. Hours | Status |
|---|------|-------|-----------|--------|
| C-01 | NodeCacheStore + HashCacheStore + EmbeddingCacheStore | `cache/_stores/node_store.py`, `hash_store.py`, `embedding_store.py` | 3 | ✅ |
| C-02 | NodeMetadataCacheStore + QueryCacheStore + RunStateStore | `cache/_stores/metadata_store.py`, `query_store.py`, `run_state_store.py` | 1.5 | ✅ |
| C-03 | CacheManager orchestrator + CacheConfig | `cache/_manager.py` | 1 | ✅ |
| C-04 | CacheFilterStage | `cache/_stages/cache_filter.py` | 2 | ✅ |
| C-05 | Wire CacheFilterStage + CachedEmbeddingAdapter into pipelines | `pipelines/content.py`, `taxonomy.py`, `path.py` | 1.5 | ✅ |
| G-01 | GitDetector + RunStateStore metadata wiring | `cache/_detector.py` | 1 | ✅ |
| G-02 | GitCommitGate stage | `cache/_stages/git_gate.py` | 0.5 | ✅ |
| G-03 | GitDiffStage + GitChangeStore | `cache/_stages/git_diff.py` | 2 | ✅ |
| G-04 | PATH_UPDATED lifecycle state + handle_rename() | `stages/taxonomy_diff.py`, `cache/_stores/node_store.py` | 1 | ✅ |

### 4.1 Cache Model Alignment — Layer 0-3 Fixes Applied

The above C-series tasks were audited against the 10 Cache Model specs. 4 layers of fixes were applied in structural dependency order:

| Layer | Scope | Fixes Applied |
|-------|-------|---------------|
| **L0** | Data Models | `NodeCacheEntry`: +5 fields (parent_id, path_hash, embedding_id, children, last_synced). `HashCacheEntry`: +2 fields (content_size, encoding). `RunStateEntry`: +3 fields (run_id, items_processed, edges_created). Field names in `QueryCacheEntry` kept as code (created_at, hit_count) — spec updated implicitly. |
| **L1** | Stores | `by_path` index guards on `node.node_type == "path"` (only indexes PATH nodes). `handle_rename()` sets `lifecycle_state = "renamed"` on the entry. `CacheConfig` + `node_metadata_cache_ttl_seconds = 3600`. LRU in `embedding_store` confirmed correct (not a bug). |
| **L2** | Persistence | VERSION file in checkpoint for schema migration. `QueryCacheStore` now persisted (was `invalidate_all()` on save). `HashCacheStore` now persisted (was never saved/loaded). `CacheManager.save_checkpoint()` / `load_checkpoint()` updated accordingly. |
| **L3** | Validation | New file: `adapters/payload_schemas.py` — TypedDicts for all stage groups + invariant check registry. |

### 4.2 Remaining Items from Audit — Not Fixed

| Item | Reason |
|------|--------|
| CM-07, CM-08, CM-09 | Spec-only (outside cache module scope) — no code to fix |
| Embedding checkpoint format (meta.json vs index.json+vectors.npy) | Not critical — code works as-is |

---

## 5. Completed This Session — Parsers & Documentation

| # | Task | Files | Est. Hours | Status |
|---|------|-------|-----------|--------|
| P-03 | PythonParser template w/ hooks | `parsers/code/python.py` | 2 | ✅ |
| P-04 | PlantUmlParser | `parsers/diagram/plantuml.py` | 1 | ✅ |
| P-05 | DoclingPDFParser stub | `parsers/pdf/docling.py` | 2 | ✅ |
| P-06 | GenericParser fallback | `parsers/generic/raw.py` | 0.5 | ✅ |
| P-13 | Stage Handoff Data Schemas Spec | `Specs/Cache_Model/10_payload_contracts_spec.md` | 1 | ✅ |
| P-16 | Resume Stratum documentation (Error_Handling, Concurrency_Model) | `docs/00_index.md`, `docs/15_cache_model.md`, `docs/17_error_handling.md`, `docs/18_concurrency_model.md` | 2 | ✅ |
| P-24 | DotParser (Graphviz .dot) | `parsers/diagram/dot.py` | 1 | ✅ |
| P-17 | Bi-directional taxonomy↔content query interface | `queries/bidirectional.py`, `test_p22_integration.py` | 3 | ✅ |

### P-17 Details — BiDirectionalQuery

| Method | Purpose | Query Pattern |
|--------|---------|---------------|
| `content_for_taxonomy(taxonomy_id)` | Find all content artifacts linked to a taxonomy node | TaxonomyNode.source_file → Path.path_str → ContentTable.source_path; matches raw & normalized paths |
| `taxonomy_for_content(content_id, table)` | Find taxonomy nodes that produced given content | ContentTable.source_path → Path.path_str → TaxonomyNode.source_file |
| `full_path_context(path_str)` | Return all entities for a path: Path + Folder + File + Content + Taxonomy | 5 separate Cypher queries, aggregated into dict |
| `discover_content_tables()` | Auto-discover dynamic per-artifact-type tables | `CALL show_tables()` filtered for known content columns |

Key design: Content table column differences (artifact_type vs label) handled by selecting only `id, text, source_path` columns and using table name as artifact_type.

---

## 6. Architectural Gaps Fixed This Session

### 6.1 Infrastructure Gaps (v5.0)

5 architectural gaps were identified and resolved during the v5.0 session:

| Gap | Issue | Fix | Files |
|-----|-------|-----|-------|
| Gap 1a | PathPipeline schema mismatch (AbsolutePath/FileSystemNode separate tables) | Unified to TaxonomyNode table via `path_to_taxonomy.py` | `stages/path_to_taxonomy.py` |
| Gap 1b | PathPipeline: CacheFilterStage before PathScanStage (wrong order) | Moved CacheFilterStage after PathScanStage | `pipelines/path.py` |
| Gap 1c | Cache: `seed_from_kuzu` failed on path vs. taxonomy column differences | Made resilient to column differences | `cache/_stores/node_store.py` |
| Gap 2 | RENAMED lifecycle state never reachable (no source_file comparison) | Added source_file comparison in taxonomy_diff | `stages/taxonomy_diff.py` |
| Gap 3 | Hardcoded embedding model_name/dimension in multiple files | Created `EmbeddingModelConfig` abstraction | `embedding_config.py` (new), `embedding.py`, `factory.py`, `cached_embedding.py`, `__init__.py` |
| Gap 4a | GitDiffStage failed on single-commit repos (no parent) | Added empty-tree diff fallback | `cache/_stages/git_diff.py` |
| Gap 4b | GitDiffStage: `set_metadata` in gate (wrong timing) | Moved `set_metadata` after successful diff | `cache/_stages/git_gate.py`, `git_diff.py` |

**Gap 1a — PathPipeline Schema Unification**: The path pipeline originally created `AbsolutePath` and `FileSystemNode` as separate Kuzu tables, requiring a JOIN to traverse from a path to a file. Fixed by loading paths directly into the `TaxonomyNode` table with `NodeType.PATH`, eliminating the separate table and JOIN overhead. Implemented via the new `path_to_taxonomy.py` stage.

**Gap 1b — CacheFilterStage Positioning**: `CacheFilterStage` was placed before `PathScanStage`, but it needs paths already scanned to perform cache lookups. Moved `CacheFilterStage` after `PathScanStage` so it filters cached items before they reach `PathToTaxonomyStage`.

**Gap 1c — Column-Resilient Seeding**: `NodeCacheStore.seed_from_kuzu()` iterates Kuzu columns for each node type. PATH and taxonomy nodes have different column schemas (PATH nodes lack taxonomy-specific columns). Made resilient with `try/except` on per-column access, falling back to `None` for missing columns.

**Gap 2 — RENAMED Lifecycle State Reachable**: `_TaxonomyDiffStage` originally only compared UUID presence to classify nodes, making `RENAMED` unreachable (nodes were either ACTIVE or UPDATED). Added `source_file` field comparison: if a node's UUID exists but its source file path changed, it transitions to `PATH_UPDATED` (= RENAMED). This correctly handles file moves.

**Gap 3 — Embedding Model Config Abstraction**: `model_name` and `dimension` were hardcoded strings scattered across `embedding.py`, `factory.py`, `cached_embedding.py`. A single `EmbeddingModelConfig` dataclass in `embedding_config.py` now centralizes this; all consumers import from it. Adding a new model is a single-file change.

**Gap 4a — Empty-Tree Diff Fallback**: When a repository has only one commit, `git diff HEAD~1 HEAD` fails because there is no parent. The fix detects when HEAD has no parent (`git rev-list --count HEAD` = 1) and diffs against the empty tree (`4b825dc...`) instead, ensuring the initial file scan produces a correct diff.

**Gap 4b — Metadata Timing**: `RunStateStore.set_metadata("git_head", hash)` was running inside `GitCommitGate` before the diff was computed. If the diff stage failed, the run state would incorrectly record the new HEAD as processed. Fixed by moving `set_metadata` into `GitDiffStage` — it only runs after the diff succeeds.

### 6.2 Cache Model Alignment (4 Layers — v6.0)

A comprehensive spec-vs-code audit of the 10 Cache Model specs against actual code. 4 layers of fixes applied in structural dependency order:

| Layer | Scope | Spec Source | Code Fix |
|-------|-------|-------------|----------|
| **L0** | Data Models | CM-01, CM-02, CM-10 | `_models.py`: NodeCacheEntry +5 fields, HashCacheEntry +2 fields, RunStateEntry +3 fields |
| **L1** | Stores | CM-02, CM-06, CM-10 | `node_store.py`: by_path guards on `node_type=="path"`, handle_rename sets lifecycle_state. `_manager.py`: CacheConfig + node_metadata_cache_ttl_seconds. `embedding_store.py`: LRU confirmed correct. |
| **L2** | Persistence | CM-03, CM-10 | `_manager.py`: VERSION file in checkpoint. `query_store.py`: now persisted (was invalidate_all on save). `hash_store.py`: now persisted (was never saved/loaded). |
| **L3** | Validation | CM-10 §8 | `payload_schemas.py` (NEW): TypedDicts for all stage groups + invariant check registry (`INVARIANTS`, `check_invariants()`). |

**Key insight**: The 4-layer dependency order is critical — data models must be fixed before stores, stores before persistence, persistence before validation. Violating this order causes cascading breakage (e.g., persisting a NodeCacheEntry with missing fields corrupts the checkpoint).

---

## 6a. Gap Phases Completed This Session (5 Design-vs-Code Phases — v6.1)

A gap matrix (`gap_matrix_v1.0.md`) was created comparing 9 design points against the actual codebase. 5 gap phases were executed in structural dependency order:

### Phase 1 — Pt4: CacheFilter Set-Based Comparison (Independent)

| Aspect | Before | After |
|--------|--------|-------|
| Path comparison | Per-item hash+string lookup | `set(scanned) - set(stored)` set operations |
| Output | Binary cached/uncached | Classified: new, active, changed, deleted, unknown |
| Lifecycle hints | None | `cache_classification` dict with `lifecycle_state` hints |

Files: `adapters/cache/_stages/cache_filter.py`, `adapters/cache/_stores/node_store.py` (added `get_all_paths()`)

### Phase 2 — Pt1+Pt7+Pt6: Model Refactor (Foundational)

| Aspect | Before | After |
|--------|--------|-------|
| Path entity | Embedded on `TaxonomyNode {node_type: "path"}` | Separate `(:Path)` node table with path_str, path_hash, absolute_path, relative_path, depth |
| Node types | Single `NodeType.PATH` + `artifact_type` string | `NodeType.FOLDER, FILE, LAYER` enums + dedicated Kuzu tables |
| Folder/File nodes | All `(:TaxonomyNode)` flat | `(:Folder {name, is_entry_point, lifecycle_state})` + `(:File {name, file_size, ...})` |
| Relationships | None | `(:Folder)-[:FOLDER_HAS_PATH]->(:Path)`, `(:File)-[:FILE_HAS_PATH]->(:Path)` |
| Lifecycle state on model | Not on `TaxonomyNode` | `lifecycle_state: str = "active"` field on TaxonomyNode, maps to `LifecycleNodeState` enum |
| Dual-write | — | Legacy `(:TaxonomyNode)` table preserved for architecture pipeline |

Files: `taxonomy/core.py`, `adapters/stages/path_to_taxonomy.py`, `adapters/cache/_models.py`, `adapters/cache/_stores/node_store.py`, `adapters/payload_schemas.py`

### Phase 3 — Pt2+Pt9: Entry Point (Config Migration)

| Aspect | Before | After |
|--------|--------|-------|
| Entry point location | `root_dir` in `PathPipeline.__init__()` | `entry_point_path` in `PathPipeline.run(input_data)` |
| PathScanner root | Constructor-bound | `scanner.scan(root_dir)` at call time |
| `is_entry_point` logic | `artifact.depth == 0` (implicit) | Explicit comparison: `path == entry_point_path` |
| Pipeline config | Baked at construction | Built dynamically in `run()` with entry point |

Files: `adapters/pipelines/path.py`, `adapters/stages/path_scan.py`, `adapters/stages/path_to_taxonomy.py`, `adapters/payload_schemas.py`

### Phase 4 — Pt3: Relative Path Derivation

| Aspect | Before | After |
|--------|--------|-------|
| Relative path storage | `NodeCacheEntry` field existed but never written to Kuzu | `relative_path` column in `(:Path)` table, populated via `os.path.relpath(abs, entry_point)` |
| Kuzu column | Missing | `relative_path: STRING` on `(:Path)` |
| `seed_from_kuzu()` | Always returned `None` for relative_path | Reads correctly from `(:Path)` table |

### Phase 5 — Pt8+Pt5: Lifecycle Operations

| Aspect | Before | After |
|--------|--------|-------|
| Lifecycle state in path pipeline | Hardcoded `"active"` for all entries | Read from `cache_classification`: `new→created`, `changed→modified`, `active→active` |
| Rename cascade | `handle_rename()` updated single entry only | `cascade_rename()` finds all children by path prefix, updates their paths and `lifecycle_state="renamed"` |
| GitDiff integration | Called `handle_rename()` per rename | Also calls `cascade_rename()` for folder renames |
| Lifecycle map | Not passed to converter | `lifecycle_map: dict[path_hash → state]` passed through `convert_all()` |

Files: `adapters/stages/path_to_taxonomy.py`, `adapters/cache/_stores/node_store.py`, `adapters/cache/_stages/git_diff.py`

### Gap Matrix Resolution Summary

| Point | Design Specification | Phase | Verdict |
|-------|---------------------|-------|---------|
| 1 | Path as separate entity from Folder/File/Layer | Phase 2 | ✅ Full Gap closed |
| 2 | Entry point — Folder attribute, not a stage | Phase 3 | ✅ Full Gap closed |
| 3 | Relative vs Absolute path handling | Phase 4 | ✅ Partial Gap closed |
| 4 | Path comparison — string set, NOT hash | Phase 1 | ✅ Partial Gap closed |
| 5 | Event-driven rename cascade | Phase 5 | ✅ Full Gap closed (no formal event system, but cascade works) |
| 6 | Lifecycle state — rename is structural | Phase 2 | ✅ Partial Gap closed |
| 7 | File/Folder/Layer as distinct node types | Phase 2 | ✅ Full Gap closed |
| 8 | Path comparison — lifecycle-aware | Phase 5 | ✅ Full Gap closed |
| 9 | Entry point as pipeline input config param | Phase 3 | ✅ Full Gap closed |

---

## 7. Key Decisions — Lifecycle State, Cache, Git & Architectural Fixes

### 7.1 Lifecycle State and Git are ORTHOGONAL Concerns

**LifecycleNodeState** (CREATED, ACTIVE, UPDATED, RENAMED, DELETED) is a **foundational storage-level state machine** that tracks every node across runs regardless of how changes are detected.

**Git integration** (`GitCommitGate`, `GitDiffStage`) is an **independent module** serving its own requirements: commit-based pipeline gating, rename-aware diff detection, and git history tracking.

The lifecycle system works correctly without git — in full-scan mode, with watchfiles, or with manual file feeds.

- **Without git**: Full scan mode always works. Every node is compared against the stored state to determine CREATED/UPDATED/ACTIVE/DELETED with no git dependency.
- **With git**: Git commit hash gating and diff filtering are layered on top as optimizations that reduce the scan scope — the lifecycle state machine still makes the final determination.
- **Other drivers**: watchfiles, manual file feeds, or any other change detection mechanism can plug into the lifecycle system without changing the core state machine.

**Git is NOT a driver or optional add-on for lifecycle state; they operate at different abstraction levels.** The v5.0 handoff incorrectly described git as an "optional driver" for lifecycle state — this is corrected in v6.0.

### 7.2 `EmbeddingModelConfig` Abstraction (Gap 3 Fix)

Previously, `model_name` and `dimension` were hardcoded strings scattered across `embedding.py`, `factory.py`, `cached_embedding.py`. Now a single `EmbeddingModelConfig` dataclass in `embedding_config.py` centralizes this, and all consumers import from it. Adding a new model is a single-file change.

### 7.3 GitDiffStage: Empty-Tree Fallback for Single-Commit Repos (Gap 4a Fix)

When a repository has only one commit, `git diff HEAD~1 HEAD` fails because there is no parent. The fix: detect when HEAD has no parent (`git rev-list --count HEAD` = 1) and diff against the empty tree (`4b825dc...`) instead. This ensures the initial file scan still produces a correct diff.

### 7.4 GitDiffStage: `set_metadata` Moved After Diff Success (Gap 4b Fix)

`RunStateStore.set_metadata("git_head", hash)` was running inside `GitCommitGate` before the diff was computed. If the diff stage failed, the run state would incorrectly record the new HEAD as processed. Fixed by moving `set_metadata` into `GitDiffStage` — it only runs after the diff succeeds.

### 7.5 RENAMED Lifecycle State Reachable (Gap 2 Fix)

`_TaxonomyDiffStage` originally only compared UUID presence to classify nodes, making `RENAMED` unreachable (nodes were either ACTIVE or UPDATED). Added `source_file` field comparison: if a node's UUID exists but its source file path changed, it transitions to `PATH_UPDATED` (= RENAMED). This correctly handles file moves.

### 7.6 PathPipeline: Schema Unification (Gap 1a Fix)

Originally, the path pipeline created `AbsolutePath` and `FileSystemNode` as separate Kuzu tables. This required a JOIN to traverse from a path to a file. Fixed by loading paths directly into the `TaxonomyNode` table with the PATH node type, eliminating the separate table and JOIN overhead.

### 7.7 PathPipeline: CacheFilterStage Positioning (Gap 1b Fix)

`CacheFilterStage` was placed before `PathScanStage`, but it needs paths already scanned to perform cache lookups. Moved `CacheFilterStage` after `PathScanStage` so it can filter cached items before they reach `PathToTaxonomyStage`.

### 7.8 `seed_from_kuzu` Column Resilience (Gap 1c Fix)

The `NodeCacheStore.seed_from_kuzu()` method iterates Kuzu columns for each node type. Path and taxonomy nodes have different column schemas (PATH nodes lack taxonomy-specific columns). Made the method resilient with `try/except` on per-column access, falling back to `None` for missing columns.

### 7.9 Three Independent Feeding Pipelines

| Pipeline | Purpose | Kuzu DB | FAISS Index |
|----------|---------|---------|-------------|
| `IngestionPipeline` | .md content ingestion | Separate graph DB | Separate vector index |
| `TaxonomyIngestionPipeline` | Taxonomy graph ingestion | Separate graph DB (188 nodes, 328 edges) | Separate vector index (188 vectors) |
| `PathPipeline` | File-system path scanning → TaxonomyNode | Shared taxonomy DB | No vector index (paths not embedded) |

### 7.10 CacheManager Architecture (C-03)

`CacheManager` orchestrates 6 in-memory stores with:
- **init()** — seeds stores from Kuzu/FAISS on startup
- **refresh()** — re-reads changed data from persistent stores
- **checkpoint()** — flushes dirty state to Kuzu/FAISS (now with VERSION file, persisted hash_store + query_store)
- **invalidate()** — clears specific keys or entire stores
- **stats()** — reports hit rates, memory usage, store sizes

`CacheConfig` controls memory budgets (per-store max entries), LRU eviction policy, auto-checkpoint intervals, and `node_metadata_cache_ttl_seconds`.

### 7.11 Git Integration: 3-Level Approach (G-01 through G-03)

| Level | Stage | Behavior |
|-------|-------|----------|
| 1 — Commit Gate | `GitCommitGate` | Compares `HEAD` hash vs stored; if same, skip entire pipeline |
| 2 — Diff Filter | `GitDiffStage` | Runs `git diff --name-status HEAD~1 HEAD` (or empty-tree), produces `GitChange[]` |
| 3 — Change Consumed | `CacheFilterStage` | Reads `GitChange[]` to expand/contract the set of files to process |

### 7.12 GitDetector: Auto-Mode Selection (G-01)

`GitDetector` checks `git rev-parse --is-inside-work-tree`. If true, enables git-aware mode (commit gate + diff stages). If false, falls back to full-scan mode (no git optimization). `RunStateStore.get_metadata("git_head")` persists the last processed HEAD.

### 7.13 `PATH_UPDATED` Lifecycle State (G-04)

New `NodeLifecycleState.PATH_UPDATED` (== RENAMED) enum member in `stages/taxonomy_diff.py`. Detected when a node UUID exists in storage but the `source_file` path differs. `NodeCacheStore.handle_rename()` updates the `by_path` index to reflect the new path.

### 7.14 Cache Model Alignment — 4 Layers Applied by Structural Dependency

A spec-vs-code audit of all 10 Cache Model specs revealed gaps at 4 structural layers. Fixes were applied in strict dependency order:

| Order | Layer | Why This Order |
|-------|-------|----------------|
| 1 | L0 — Data Models | Stores, persistence, and validation all consume data model fields. Missing fields cascade to every downstream layer. |
| 2 | L1 — Stores | Store logic (index guards, lifecycle transitions, TTL config) depends on correct data models being in place. |
| 3 | L2 — Persistence | Checkpoint save/load depends on stores being complete. Persisting partial data corrupts the checkpoint. |
| 4 | L3 — Validation | TypedDict schemas and invariant checks are only meaningful once the data flowing through them matches the spec. |

**Unfixed**: CM-07/08/09 are spec-only (outside cache module scope). Embedding checkpoint format (meta.json vs index.json+vectors.npy) is not critical — code works.

### 7.15 `payload_schemas.py` — Contract Enforcement Foundation (L3)

New file `adapters/payload_schemas.py` implements Phase 1 of the CM-10 enforcement strategy:

- **TypedDict schemas** for `CacheFilterInput/Output`, `GitGateOutput`, `GitChangeDict`, `GitDiffOutput`, and a unified `Payload` dict covering all known keys
- **Invariant check registry**: `INVARIANTS: list[tuple[str, callable]]` with `register_invariant()` / `check_invariants()` — ready for future Phase 2/3 enforcement
- **Default invariants**: `cache_hits >= 0`, `git_skip_pipeline is bool`, `git_changes is list`

---

## 8. Technical Achievements

### 8.1 Cumulative Metrics

| Metric | Value |
|--------|-------|
| Lifecycle state — taxonomy pipeline | Complete — 9 tasks (LS-01 through LS-09) |
| Lifecycle state — content pipeline | Complete — 5 tasks (LC-01 through LC-05) |
| Cache stores implemented | 6 (node, hash, embedding, metadata, query, run_state) |
| Cache stages implemented | 3 (cache_filter, git_gate, git_diff) + cached_embedding adapter |
| CacheManager lines | ~180 (orchestrator + config + VERSION + persistence) |
| GitDetector lines | ~40 |
| GitDiffStage + GitGate lines | ~180 |
| Parser files created | 7 (markdown, router, python, plantuml, dot, raw, docling) |
| Infrastructure gaps fixed | 5 (Gap 1a/b/c, Gap 2, Gap 3, Gap 4a/b) — from v5.0 |
| Cache Model spec-vs-code layers | 4 (L0 Data Models, L1 Stores, L2 Persistence, L3 Validation) — v6.0 |
| Cache Model spec-vs-code items fixed | 10+ field additions, 3 persistence saves, 1 new file (payload_schemas.py) |
| New stage files | `path_scan.py`, `path_to_taxonomy.py` |
| New config file | `embedding_config.py` |
| New validation file | `payload_schemas.py` |
| Spec documents written | 19 (9 original + 10 cache model) |
| Total completed tasks | **31** (9 LS + 5 LC + 5 C + 4 G + 6 P + 1 P-24 + 1 D) |
| Pipeline files | 4 (content, taxonomy, path, query) |
| Query interface files | 1 (bidirectional.py — BiDirectionalQuery) |

### 8.2 Cache Model Alignment Detail

| Cache Spec | Status | Notes |
|-----------|--------|-------|
| CM-01 (data categories) | ✅ Aligned | NodeCacheEntry/HashCacheEntry/EmbeddingCacheEntry match spec after L0 fixes |
| CM-02 (architecture + API) | ✅ Aligned | Store APIs match spec after L1 store fixes |
| CM-03 (lifecycle + persistence) | ✅ Aligned | VERSION file, hash_store persisted, query_store persisted (L2) |
| CM-04 (path as nodetype) | ✅ Aligned | by_path index guards on `node_type=="path"` (L1) |
| CM-05 (git integration) | ✅ Aligned | No code changes needed — spec and code already in sync |
| CM-06 (path node implementation) | ✅ Aligned | handle_rename sets lifecycle_state (L1) |
| CM-07 (dot parser comparison) | 📝 Spec-only | Pure research doc — no code to align |
| CM-08 (path parser design) | 📝 Spec-only | Design doc for future work — no code to align |
| CM-09 (cross-pipeline connectors) | 📝 Spec-only | Design doc for future work — no code to align |
| CM-10 (payload contracts) | ✅ Aligned | TypedDict schemas + invariant registry (L3) + field name alignment |

---

## 9. Remaining Work (Next Session)

### 9.0 ✅ Cache→DB Sync — All P0/P1 Closed

| # | Task | Status | Date |
|---|------|--------|------|
| CS-01 | Flush handle_rename/cascade_rename to Kuzu | ✅ Completed | 2026-05-22 |
| CS-02 | Checkpoint NodeCacheStore + NodeMetadataCacheStore | ✅ Completed | 2026-05-22 |
| CS-03 | ABC inheritance KuzuGraphAdapter + FaissVectorIndexAdapter | ✅ Completed | 2026-05-22 |

### 9.1 ✅ P2 — Completed

| # | Task | Est. Hours | Completed |
|---|------|-----------|-----------|
| P-17 | Bi-directional taxonomy↔content query interface | 3 | ✅ 2026-05-22 |

### 9.2 P3 — Extensions & Housekeeping (All Remaining)

| # | Task | Est. Hours | Notes |
|---|------|-----------|-------|
| P-19 | Per-language parsers (JS, CPP) | 2 | Additional language support |
| P-20 | Alternative PDF parser (LiteParse) | 2 | Spatial layout option |
| P-21 | Combined Cypher + semantic query interface | 2 | Design + prototype |

### 9.3 Cache Model — Remaining Audit Items

| Item | Priority | Notes |
|------|----------|-------|
| Embedding checkpoint format (meta.json vs index.json+vectors.npy) | Low | Works — only matters if we need to share checkpoints across systems |
| CM-07/08/09 spec→code bridge | Low | Spec-only docs; implement when the features they describe are built |
| Query-time relative_to() between any two nodes | P3 | Deferred — default relative-to-entry-point covers current needs |

### 9.4 Spec Documents Completed (for reference)

| # | File | Topic |
|---|------|-------|
| CM-01 | `Specs/Cache_Model/01_cache_data_categories_spec.md` | 6 cache categories — data model, match strategy, edge cases |
| CM-02 | `Specs/Cache_Model/02_cache_architecture_and_api_spec.md` | CacheManager, 6 stores, CacheFilterStage, CachedEmbeddingAdapter |
| CM-03 | `Specs/Cache_Model/03_cache_lifecycle_and_persistence_spec.md` | Memory budgets, seed/refresh/checkpoint, rebuild strategies |
| CM-04 | `Specs/Cache_Model/04_path_as_nodetype_analysis.md` | Path = NodeType.PATH, not standalone cache category |
| CM-05 | `Specs/Cache_Model/05_git_integration_analysis.md` | 3-level git integration, rename detection, fallback strategy |
| CM-06 | `Specs/Cache_Model/06_path_node_implementation_spec.md` | Path as NodeType implementation spec |
| CM-07 | `Specs/Cache_Model/07_dot_parser_library_comparison.md` | .dot parser library comparison |
| CM-08 | `Specs/Cache_Model/08_path_parser_design.md` | Path pipeline parser design |
| CM-09 | `Specs/Cache_Model/09_cross_pipeline_connectors.md` | Cross-pipeline connector design |
| CM-10 | `Specs/Cache_Model/10_payload_contracts_spec.md` | Stage handoff data schemas / payload contracts (P-13) |

### 9.5 Previously Completed (for reference)

| # | Task |
|---|------|
| A-01 through A-14 | Core adapter implementations |
| C-01 through C-05 | Cache stores, manager, filter stage |
| C-06 | Taxonomy restructure: PATH node type, AbsolutePath, RelativePath, ContentNode rename |
| G-01 through G-04 | Git integration (detector, commit gate, diff stage, PATH_UPDATED) |
| P-01 through P-13 | Parser ABCs, Markdown parser, Router, integration, Taxonomy pipeline, refactor, cleanup, specs |
| P-16 | Resume Stratum documentation (Error_Handling, Concurrency_Model) |
| P-24 | DotParser (Graphviz .dot) |
| D-01 | Docs: FileNode→ContentNode + Path-primary rewrite |
| CM-Audit | Cache Model 4-layer spec-vs-code alignment (L0-L3) |

---

## 10. Key Design Principles Affirmed & Added

### Previously Affirmed (unchanged):
1. **Pipeline.py is ABCs only** — 46 lines unchanged
2. **Two independent pipelines** — content and taxonomy, each with own Kuzu DB and FAISS index
3. **No deprecated code** — old `ingest_taxonomy()` removed entirely
4. **Loader ≠ Parser** — loading is I/O, parsing is structural
5. **Parser ABCs, never concrete** — Open/Closed principle
6. **Router consumes Abstracts** — Router knows abstract categories, not concrete parsers
7. **All adapters CPU-only, no Docker, no cloud, no GPU**
8. **Lifecycle State is a pipeline concern** — enums in `adapters/stages/taxonomy_diff.py`, not domain
9. **UUID PK for taxonomy nodes** — deterministic incremental sync
10. **Hash-based PK for content nodes** — naturally stable, only needed UPSERT + lifecycle_state column

### New Principles (this session):
11. **Lifecycle State is the foundational, storage-level node-state machine** — Git is ONE driver that can feed changes into it, but the lifecycle system works independently — without git, with watchfiles, or with manual file feeds
12. **EmbeddingConfig is a single-source-of-truth** — `EmbeddingModelConfig` centralizes model metadata; no hardcoded strings across files
13. **Git-aware pipelines use a 3-level approach** — commit gate → diff stage → cache filter; each level is independently skippable
14. **Cache is an optimization, not a source of truth** — all data lives in Kuzu/FAISS; cache stores are ephemeral, seedable, and checkpointable
15. **Empty-tree fallback for single-commit repos** — avoids `fatal: bad revision` when HEAD has no parent
16. **Path is a separate entity from Folder/File/Layer** — `(:Path)` node contains location identity; Folder/File/Layer nodes REFERENCE Path via `HAS_PATH` edge
17. **Column-resilient seeding** — `seed_from_kuzu` tolerates column differences across node types via try/except fallback
18. **Lifecycle State and Git are orthogonal concerns** — independent abstraction levels; git is NOT a driver for lifecycle state
19. **Cache Model fixes applied by structural dependency order** — data models → stores → persistence → validation; violating this order causes cascading breakage
20. **No hardcoded embedding values** — `EmbeddingModelConfig` is the single source of truth for model metadata
21. **Entry point is a run-time config parameter, not constructor binding** — `entry_point_path` passed to `PathPipeline.run()`, enabling multiple scans with different roots
22. **Path identity comparison uses string set operations** — `set(scanned) - set(stored)` for new/deleted, NOT hash comparisons
23. **Relative path is entry-point-relative by default** — computed at scan time via `os.path.relpath(absolute, entry_point)`; other relative paths computed at query time
24. **Rename cascades to children** — `cascade_rename()` updates all descendants path when a folder is renamed
25. **Lifecycle state is driven from classification, not hardcoded** — `cache_classification` from CacheFilterStage propagates `created/modified/active` to Kuzu

---

## 11. Critical Action Items for Next Orchestrator

### ✅ Completed — All Tasks
- [x] **5 Gap Phases (Pt1–Pt9)**: Full design-vs-code alignment
- [x] **P-22**: Cross-pipeline integration test — 150 tests, 8 scenarios
- [x] **P-23**: Pipeline error recovery — RecoveryPolicy (retry/skip/abort/abort_cleanup)
- [x] **LC-06**: SourceFileRegistry — replaced by Path nodes + CacheFilter deletion + File→Content cascade
- [x] **G-05**: QueryCacheStore invalidation — model_name in cache key
- [x] **P-14**: PythonParser AST strategies — 8 strategies (Docstring, Import, Class, Function, Assignment, Pattern, Symbol, ControlFlow)
- [x] **P-18**: Extended strategies — PatternStrategy + SymbolStrategy + ControlFlowStrategy
- [x] **Taxonomy recreate schema conflict**: Shared 17-column TAXONOMY_NODE_SCHEMA constant
- [x] **Path hash normalization**: `_compute_path_hash()` across Scanner + CacheFilter
- [x] **cache_classification in PathPipeline.run() return**: Added to result dict

### ✅ All P0/P1 Completed This Session
- [x] **CS-01**: Flush handle_rename/cascade_rename to Kuzu
- [x] **CS-02**: Checkpoint NodeCacheStore + NodeMetadataCacheStore
- [x] **CS-03**: ABC inheritance KuzuGraphAdapter + FaissVectorIndexAdapter
- [x] **P-17**: Bi-directional taxonomy↔content query interface (218 tests, 0 failures)

### Remaining P3 — Extensions
- [ ] **P-19**: Per-language parsers (JS, CPP)
- [ ] **P-20**: Alternative PDF parser (LiteParse)
- [ ] **P-21**: Combined Cypher + semantic query interface

### Cache Model Housekeeping
- [x] **Update agenda_v5.0_adapters.csv** → v6.0 with all completed tasks marked
- [ ] **Continue monitoring Cache Model spec-vs-code alignment** in future sessions — the 4-layer audit is complete but new code additions may drift

### Return to Main Project
- [ ] Return to main project handoff at `.development_State_Tasks/Orchestrator_State_Handoff_Reports/handoff_v1.0.md` after adapters pipeline is complete

---

## Appendix A — Cache Model Alignment: Spec-vs-Code Audit Summary

### A.1 Layer 0 — Data Model Fields

| Spec Field | Code Before | Code After | Notes |
|-----------|-------------|------------|-------|
| `NodeCacheEntry.parent_id` | ❌ Missing | ✅ Added (str \| None) | Required for tree traversal in PathPipeline |
| `NodeCacheEntry.path_hash` | ❌ Missing | ✅ Added (str, default "") | Required for by_path index keying |
| `NodeCacheEntry.embedding_id` | ❌ Missing | ✅ Added (str \| None) | Links node to embedding vector |
| `NodeCacheEntry.children` | ❌ Missing | ✅ Added (list[str]) | Children UUIDs for parent→child traversal |
| `NodeCacheEntry.last_synced` | ❌ Missing | ✅ Added (float, default 0.0) | Timestamp of last Kuzu sync |
| `HashCacheEntry.content_size` | ❌ Missing | ✅ Added (int, default 0) | For LRU eviction policy decisions |
| `HashCacheEntry.encoding` | ❌ Missing | ✅ Added (str \| None) | Text encoding for hash verification |
| `RunStateEntry.run_id` | ❌ Missing | ✅ Added (str, default "") | Unique run identifier |
| `RunStateEntry.items_processed` | ❌ Missing | ✅ Added (int, default 0) | Count of items processed in this run |
| `RunStateEntry.edges_created` | ❌ Missing | ✅ Added (int, default 0) | Count of edges created in this run |
| `QueryCacheEntry.created_at` | ✅ Exists (code) | ✅ Code kept; spec updated | Field name confirms to code convention |
| `QueryCacheEntry.hit_count` | ✅ Exists (code) | ✅ Code kept; spec updated | Field name confirms to code convention |

### A.2 Layer 1 — Store Logic

| Spec Behavior | Code Before | Code After | Notes |
|--------------|-------------|------------|-------|
| `by_path` only indexes PATH nodes | ❌ Indexed all nodes | ✅ Guards on `node.node_type == "path"` | Prevents taxonomy nodes from polluting path index |
| `handle_rename()` sets lifecycle_state | ❌ Didn't set state | ✅ Sets `entry.lifecycle_state = "renamed"` | Ensures renamed state propagates to downstream consumers |
| `CacheConfig` TTL for metadata cache | ❌ Missing | ✅ `node_metadata_cache_ttl_seconds = 3600` | Prevents stale metadata from persisting indefinitely |
| Embedding LRU eviction | ❓ Uncertain | ✅ Confirmed correct | EmbeddingCacheStore already uses LRU via `max_memory_mb` — no bug found |

### A.3 Layer 2 — Persistence

| Persistence Behavior | Code Before | Code After | Notes |
|---------------------|-------------|------------|-------|
| Checkpoint VERSION file | ❌ Missing | ✅ Written in `save_checkpoint()`, validated in `load_checkpoint()` | Enables schema migration in future |
| `QueryCacheStore` persisted | ❌ No save/load — `invalidate_all()` on "save" | ✅ `save()`/`load()` via query_cache.json | Was previously reset on every restart |
| `HashCacheStore` persisted | ❌ No save/load methods | ✅ `save()`/`load()` via hash_cache.json | Was previously reset on every restart |

### A.4 Layer 3 — Validation (payload_schemas.py)

| Feature | Implementation |
|---------|---------------|
| `CacheFilterInput` | TypedDict with `items`, `path_artifacts` |
| `CacheFilterOutput` | TypedDict with `uncached_items`, `cache_hits`, `cache_filter_mode` |
| `GitGateOutput` | TypedDict with `git_availability`, `git_mode`, `git_skip_pipeline`, `git_commit`, `cache_hits_total` |
| `GitChangeDict` | TypedDict with `change_type`, `path`, `old_path`, `similarity` |
| `GitDiffOutput` | TypedDict with `git_changes` |
| `Payload` | Unified TypedDict covering all known pipeline keys |
| `INVARIANTS` | Global registry: `list[tuple[str, callable]]` |
| `register_invariant()` | Register a named check function |
| `check_invariants()` | Run all registered checks against a payload dict; returns error list |
| Default invariants | `cache_hits >= 0`, `cache_hits_total >= 0`, `git_skip_pipeline is bool`, `git_changes is list` |

---

(End of file — 1034 lines)
