# Stratum — Orchestrator State Handoff (Adapters Pipeline)

## Metadata

| Field | Value |
|-------|-------|
| Report Version | `v5.0_adapters` |
| Date | `2026-05-21` |
| Context Window | `Adapters Pipeline Session` |
| Project | Stratum — File System Layered Graph |
| Repo Root | `D:\Agent_Skills\GitNexus\gitnexus\docs\File_System_Layered_Graph` |
| Previous Report | `adapters/.project_management/Orchestrator_State_Handoffs/handoff_v4.0_adapters.md` |
| Task Agenda CSV | `Orchestrator_State_Handoffs/agenda_v4.0_adapters.csv` |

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
| Parser files | 8 (`adapters/parsers/` — markdown, code/python, diagram/plantuml, diagram/dot, generic/raw, pdf/docling, router) |
| Spec documents | 19 (9 original + 10 cache model) |
| `embedding_config.py` | New — removes hardcoded model_name/dimension constants |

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
├── cache/                         # Cache module (7 stores + manager + 3 stages + detector)
│   ├── _manager.py                # CacheManager orchestrator + CacheConfig (C-03)
│   ├── _detector.py               # GitDetector — detects git availability (G-01)
│   ├── _stores/
│   │   ├── __init__.py
│   │   ├── node_store.py          # NodeCacheStore — by_path/by_type indexes, LRU eviction (C-01, handle_rename G-04)
│   │   ├── hash_store.py          # HashCacheStore — content hash lookup (C-01)
│   │   ├── embedding_store.py     # EmbeddingCacheStore — cached embeddings (C-01)
│   │   ├── metadata_store.py      # NodeMetadataCacheStore — metadata API (C-02)
│   │   ├── query_store.py         # QueryCacheStore — query result cache (C-02)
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
├── parsers/                       # 8 parser files (4 categories + router)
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
        ├── handoff_v5.0_adapters.md  ← This file
        └── agenda_v4.0_adapters.csv  ← Task agenda (updated)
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

---

## 6. Architectural Gaps Fixed This Session

5 architectural gaps were identified and resolved during this session:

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

---

## 7. Key Decisions — Lifecycle State, Cache, Git & Architectural Fixes

### 7.1 Lifecycle State is the Foundational Architecture

`LifecycleNodeState` (CREATED, ACTIVE, UPDATED, RENAMED, DELETED) is a **pipeline-level state machine** that tracks every node across runs. It answers the "what changed" question at the storage level, regardless of how changes are detected.

Git integration (`GitCommitGate`, `GitDiffStage`) is an **optional driver** that can detect changes and feed them into the lifecycle system. Git answers the "why it changed" question at the repository level — but lifecycle state works independently:

- **Without git**: Full scan mode always works. Every node is compared against the stored state to determine CREATED/UPDATED/ACTIVE/DELETED with no git dependency.
- **With git**: Git commit hash gating and diff filtering are layered on top as optimizations that reduce the scan scope — the lifecycle state machine still makes the final determination.
- **Other drivers**: watchfiles, manual file feeds, or any other change detection mechanism can plug into the lifecycle system without changing the core state machine.

Lifecycle state and git are **independent concerns**. The lifecycle state machine is the architectural foundation; git is one of several possible drivers that feed changes into it. The system runs correctly without git.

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
- **checkpoint()** — flushes dirty state to Kuzu/FAISS
- **invalidate()** — clears specific keys or entire stores
- **stats()** — reports hit rates, memory usage, store sizes

`CacheConfig` controls memory budgets (per-store max entries), LRU eviction policy, and auto-checkpoint intervals.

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

---

## 8. Technical Achievements

| Metric | Value |
|--------|-------|
| Lifecycle state — taxonomy pipeline | Complete — 9 tasks (LS-01 through LS-09) |
| Lifecycle state — content pipeline | Complete — 5 tasks (LC-01 through LC-05) |
| Cache stores implemented | 6 (node, hash, embedding, metadata, query, run_state) |
| Cache stages implemented | 3 (cache_filter, git_gate, git_diff) + cached_embedding adapter |
| CacheManager lines | ~120 (orchestrator + config) |
| GitDetector lines | ~40 |
| GitDiffStage + GitGate lines | ~180 |
| Parser files created | 5 (python.py, plantuml.py, dot.py, raw.py, docling.py) |
| Architectural gaps fixed | 5 (Gap 1a/b/c, Gap 2, Gap 3, Gap 4a/b) |
| New stage files | `path_scan.py`, `path_to_taxonomy.py` |
| New config file | `embedding_config.py` |
| Spec documents written this session | 4 (CM-07, CM-08, CM-09, CM-10) |
| Total completed tasks | **30** (9 LS + 5 LC + 5 C + 4 G + 5 P + 1 P-24 + 1 D) |
| Pipeline files | 4 (content, taxonomy, path, query) |

---

## 9. Remaining Work (Next Session)

### 9.1 P2 — Testing & Error Handling

| # | Task | Est. Hours | Depends On | Notes |
|---|------|-----------|------------|-------|
| P-22 | Cross-pipeline integration test (Path→Content→Taxonomy) | 2 | C-05, G-04 | Full round-trip with all 3 pipelines sharing cache |
| P-23 | Pipeline error recovery (retry, skip, abort) | 2 | None | Formal error handling in stage execution |
| P-17 | Phase 2: Bi-directional taxonomy↔content binding | 3 | C-05, P-03/04/06 | Blocked until use case clarified |
| LC-06 | SourceFileRegistry + deletion detection for content (deferred) | 1 | C-05 | Requires file tracking state across runs |

### 9.2 P3 — Extensions & Housekeeping

| # | Task | Est. Hours | Notes |
|---|------|-----------|-------|
| G-05 | QueryCacheStore fallback when embedding model changes | 1 | Orphaned keys under old model_name; require invalidation |
| P-14 | Complete PythonParser full implementation (AST-based) | 2 | Multi-strategy AST symbol docstring (superseded by P-03 template) |
| P-15 | Complete PlantUmlParser implementation | 1 | Reads PlantUML DSL from text blocks (superseded by P-04 template) |
| P-18 | Extended CodeParser strategies (AST, symbol-based) | 2 | Extend PythonParser |
| P-19 | Per-language parsers (JS, CPP) | 2 | Additional language support |
| P-20 | Alternative PDF parser (LiteParse) | 2 | Spatial layout option |
| P-21 | Combined Cypher + semantic query interface | 2 | Design + prototype |

### 9.3 Spec Documents Completed (for reference)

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

### 9.4 Previously Completed (for reference)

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
16. **Path pipeline shares taxonomy DB** — paths are TaxonomyNode entries (type=PATH), not a separate store
17. **Column-resilient seeding** — `seed_from_kuzu` tolerates column differences across node types via try/except fallback

---

## 11. Critical Action Items for Next Orchestrator

### Layer 0 — Testing (no dependencies)
- [ ] **P-22**: Cross-pipeline integration test (Path→Content→Taxonomy) — full round-trip with shared cache
- [ ] **P-23**: Pipeline error recovery (retry, skip, abort) — formal error handling in stage execution

### Layer 1 — Cleanup & Edge Cases
- [ ] **G-05**: QueryCacheStore invalidation when embedding model changes (P3)
- [ ] **LC-06**: SourceFileRegistry + deletion detection for content pipeline (deferred to P2)
- [ ] **P-17**: Phase 2 bi-directional taxonomy↔content binding (blocked until use case clarified)

### Layer 2 — Extensions (P3)
- [ ] **P-14**: Complete PythonParser w/ AST-based strategies
- [ ] **P-15**: Complete PlantUmlParser implementation
- [ ] **P-18**: Extended CodeParser strategies (AST, symbol-based)
- [ ] **P-19**: Per-language parsers (JS, CPP)
- [ ] **P-20**: Alternative PDF parser (LiteParse)
- [ ] **P-21**: Combined Cypher + semantic query interface

### Return to Main Project
- [ ] Return to main project handoff at `.development_State_Tasks/Orchestrator_State_Handoff_Reports/handoff_v1.0.md` after adapters pipeline is complete
