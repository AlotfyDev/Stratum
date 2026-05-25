# Stratum — Orchestrator State Handoff (Adapters Pipeline)

## Metadata

| Field | Value |
|-------|-------|
| Report Version | `v4.0_adapters` |
| Date | `2026-05-20` |
| Context Window | `Adapters Pipeline Session` |
| Project | Stratum — File System Layered Graph |
| Repo Root | `D:\Agent_Skills\GitNexus\gitnexus\docs\File_System_Layered_Graph` |
| Previous Report | `adapters/.project_management/Orchestrator_State_Handoffs/handoff_v3.0_adapters.md` |
| Task Agenda CSV | `Orchestrator_State_Handoffs/agenda_v4.0_adapters.csv` |

---

## 1. Context Snapshot

### 1.1 Pipeline Metrics

| Metric | Value |
|--------|-------|
| Taxonomy nodes | 188 (UUID STRING PK — stable across runs) |
| Taxonomy edges | 328 (19 rel tables) |
| Content artifacts (tested) | Stratum .md files through IngestionPipeline |
| Embedding dimension | 384 (float32, e5-small ONNX CPU) |
| Kuzu mode | embedded LPG (v0.11.3), two independent DBs |
| FAISS mode | IndexIDMap(IndexFlatIP), two independent indexes |
| Pipeline ABCs | 46 lines (unchanged) |
| Stage files | 9 (`adapters/stages/`) |
| Pipeline files | 3 (`adapters/pipelines/`) |
| Cache Model specs | 6 (`Specs/Cache_Model/01-06`) |
| Spec documents | 14 (9 original + 5 cache model) |

### 1.2 Lifecycle State — Complete

All 14 lifecycle state tasks (LS-01 through LS-09, LC-01 through LC-05) completed and smoke-tested this session.

### 1.3 Adapters Directory Layout (Updated)

```
adapters/
├── __init__.py                    # Public exports
├── interfaces.py                  # EmbeddingAdapter, GraphDBAdapter, VectorIndexAdapter (ABCs + update_node/remove)
├── embedding.py                   # ONNXEmbeddingAdapter → e5-small via onnxruntime CPU
├── graph.py                       # KuzuGraphAdapter → Kuzu v0.11.3 embedded LPG (has update_node)
├── vector_index.py                # FaissVectorIndexAdapter → FAISS IndexIDMap(IndexFlatIP) (has remove)
├── pipeline.py                    # ABCs only: ProcessingUnit, Stage, Pipeline, Loader (46 lines)
├── factory.py                     # AdapterFactory — DI-ready creation
├── taxonomy_ingestion.py          # Cleaned — no deprecated code
├── cache/                         # Cache module (specs complete, implementation pending)
│   └── ...
├── stages/                        # 9 modular stage files
│   ├── load.py                    # DiskFileLoader, DirectoryLoader stages
│   ├── parse.py                   # ParseStage (wraps parser ABCs)
│   ├── embed.py                   # EmbedUnit — embeds text with empty-text guard
│   ├── graph_storage.py           # GraphStorageUnit — UPSERT + lifecycle_state column (LC-01/LC-02)
│   ├── vector_index.py            # VectorIndexUnit — remove() before add() for idempotence (LC-03)
│   ├── taxonomy_load.py           # TaxonomyLoader as Stage
│   ├── taxonomy_graph_storage.py  # Taxonomy Graph Storage — UUID PK, MERGE enums, lifecycle-aware classify/edge (LS-03/05/06/07)
│   ├── taxonomy_diff.py           # _TaxonomyDiffStage — diffs in-memory vs stored DB (LS-04)
│   └── query.py                   # QueryStage — Cypher + semantic search
├── pipelines/                     # 3 pipeline files
│   ├── content.py                 # IngestionPipeline — mode="recreate|incremental" (LC-04). ContentNode replaces FileNode. Path lookup via ASSOCIATED_WITH.
│   ├── taxonomy.py                # TaxonomyIngestionPipeline — _TaxonomyDiffStage + mode (LS-08)
│   └── query.py                   # SemanticPipeline — combined search
└── .project_management/
    ├── Specs/
    │   ├── (9 original specs)
    │   └── Cache_Model/           # 5 Cache Model specs (NEW)
    │       ├── 01_cache_data_categories_spec.md
    │       ├── 02_cache_architecture_and_api_spec.md
    │       ├── 03_cache_lifecycle_and_persistence_spec.md
    │       ├── 04_path_as_nodetype_analysis.md
    │       ├── 05_git_integration_analysis.md
    │       └── 06_path_node_implementation_spec.md
    └── Orchestrator_State_Handoffs/
        ├── handoff_v4.0_adapters.md  ← This file
        └── agenda_v4.0_adapters.csv  ← Task agenda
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

## 4. Key Decisions — Lifecycle State Architecture

### 4.1 Lifecycle State is a Pipeline Concern, Not a Domain Concern

`LifecycleNodeState` / `LifecycleEdgeState` enums live in `adapters/stages/taxonomy_diff.py`, not in `taxonomy/core.py`. The domain model remains unchanged — lifecycle tracking is a storage-level concern managed by the ingestion pipeline.

### 4.2 UUID STRING PK for Taxonomy (Deterministic Across Runs)

Taxonomy nodes use UUID strings as primary keys. This ensures the same logical node (e.g. "file-system") gets the same ID every run, enabling incremental sync. The `_TaxonomyNodeInsertUnit` checks for existing nodes by UUID and either `update_node()` or `insert_node()` accordingly.

### 4.3 Hash-Based INT64 PK for Content (Naturally Stable)

Content pipeline nodes use hash-based INT64 IDs derived from `source_path:line_span:parser_name`. These are already deterministic across runs. Content changes focused on adding the `lifecycle_state` column and replacing `CREATE` with UPSERT.

### 4.4 `mode="recreate"` vs `mode="incremental"`

| Mode | Behavior |
|------|----------|
| `recreate` | Drop all tables, rebuild schema, insert everything fresh |
| `incremental` | `_TaxonomyDiffStage` diffs in-memory vs stored DB; units skip ACTIVE nodes, delete DELETED rels, and create/update only as needed |

### 4.5 `_TaxonomyDiffStage` Algorithm

1. Queries all stored `TaxonomyNode` rows from Kuzu
2. For each node in the in-memory taxonomy: if UUID not in stored → CREATED; if UUID in stored but name/description differs → UPDATED; if UUID in stored and unchanged → ACTIVE
3. For stored UUIDs not in current taxonomy → DELETED
4. Edge diff uses set operations on (src, tgt, rel) tuples: current - stored = CREATED, stored & current = ACTIVE, stored - current = DELETED

### 4.6 Two Independent Feeding Pipelines (unchanged)

| Pipeline | Purpose | Kuzu DB | FAISS Index |
|----------|---------|---------|-------------|
| `IngestionPipeline` | .md content ingestion | Separate graph DB | Separate vector index |
| `TaxonomyIngestionPipeline` | Taxonomy graph ingestion | Separate graph DB (188 nodes, 328 edges) | Separate vector index (188 vectors) |

### 4.7 Cache Model: 6 In-Memory Stores (Spec Complete)

All 5 Cache Model specs are complete and architecturally reviewed (PASS_WITH_FIXES):

| Spec | Purpose | Status |
|------|---------|--------|
| 01 — Data Categories | 6 categories: Nodes, Node Metadata, Embeddings, Text Hashes, Query Cache, Run State | ✅ |
| 02 — Architecture + API | CacheManager, 6 stores, CacheFilterStage, CachedEmbeddingAdapter | ✅ |
| 03 — Lifecycle + Persistence | Memory budgets, seed/refresh/checkpoint/rebuild strategies | ✅ |
| 04 — Path as NodeType | Path = NodeType.PATH in taxonomy, NOT standalone cache category | ✅ |
| 05 — Git Integration | 3-level integration (commit gate / diff filter / full git), rename detection saves full rebuilds | ✅ |

Key architectural decisions: Cache lives in Adapters layer (no ABCs in Application), Path is NodeType (not cache category), GitCommitStore uses RunStateStore.get_metadata()/set_metadata().

### 4.8 Deferred: SourceFileRegistry for Content Deletion Detection

Deletion detection in the content pipeline (LC-06) requires tracking which files existed on the previous run. Deferred to P2 — the initial incremental implementation supports update/create but not delete detection.

### 4.9 Path is the Primary Node Type

Path (`NodeType.PATH`) is the FIRST class of node in the system. Every other node (FileSystemNode, ContentNode, TaxonomyNode) MUST associate with an AbsolutePath via `ASSOCIATED_WITH`. This replaces:
- `FileSystemNode.absolute_path` (string property — **removed**)
- `Path.associated_file_id` (reversed direction — ContentNode now links TO Path)
- `FileNode` (renamed to `ContentNode` for clarity — it carries content, not being just a "file")

### 4.10 AbsolutePath vs RelativePath

| Type | Scope | Multiplicity | Requirement |
|------|-------|-------------|-------------|
| AbsolutePath | System-wide, rooted | Exactly one per file | Mandatory for every entity |
| RelativePath | Contextual, relative to starting point | Multiple instances | Optional, for context-specific references |

---

## 5. Technical Achievements (verified this session)

| Metric | Value |
|--------|-------|
| ABC methods added | `update_node()` + `remove()` |
| Concrete implementations | `KuzuGraphAdapter.update_node()` + `FaissVectorIndexAdapter.remove()` |
| PK strategy change | Taxonomy: INT64 → UUID STRING; Content: hash-based INT64 (unchanged) |
| New stage file | `adapters/stages/taxonomy_diff.py` (111 lines) |
| Files modified | `interfaces.py`, `graph.py`, `vector_index.py`, `graph_storage.py`, `vector_index.py` (stages), `taxonomy_graph_storage.py`, `content.py` (pipelines), `taxonomy.py` (pipelines) |
| Smoke tests passed | LS-09 (taxonomy recreate + incremental), LC-05 (content first run + incremental re-run + recreate) |
| Total completed tasks this session | **14** (9 LS + 5 LC) |
| Cache Model specs written | **5** (01-05: categories, architecture, lifecycle, path-as-nodetype, git) |
| Spec review issues fixed | **3** (path_store.py ref removed, RunStateStore metadata API, git retry logic) |

---

## 6. Remaining Work (Next Session)

### 6.1 P1 — Cache Implementation (Blocking Pipeline Integration)

| # | Task | Est. Hours | Depends On | Notes |
|---|------|-----------|------------|-------|
| C-01 | NodeCacheStore + HashCacheStore + EmbeddingCacheStore | 3 | 02_cache_architecture_spec | Core stores: in-memory dicts, by_path/by_type indexes, LRU eviction |
| C-02 | NodeMetadataCacheStore + QueryCacheStore + RunStateStore | 1.5 | 02_cache_architecture_spec | Lightweight indexes + metadata API + persistence |
| C-03 | CacheManager orchestrator + CacheConfig | 1 | C-01, C-02 | Central manager: init, refresh, checkpoint, invalidate, stats |
| C-04 | CacheFilterStage (stage that reads stores to skip known items) | 2 | C-03 | Filters out cached paths/hashes/embeddings before downstream stages |
| C-05 | Wire CacheFilterStage + CachedEmbeddingAdapter into both pipelines | 1.5 | C-04 | Insert into TaxonomyIngestionPipeline + IngestionPipeline |
| C-06 | Taxonomy restructure: PATH node type, AbsolutePath, RelativePath, ContentNode rename, relationship fixes | 3 | 04_path_as_nodetype | Add PATH enum, AbsolutePath, RelativePath, rename FileNode→ContentNode, remove absolute_path property, reverse associated_file_id, add ASSOCIATED_WITH relations |

> **Note:** C-06 is now **COMPLETED** — the taxonomy restructure (PATH node type, AbsolutePath, RelativePath, ContentNode rename, relationship fixes) has been implemented by the core taxonomy agent.

### 6.2 P1 — Git Integration (Depends on Cache Foundation)

| # | Task | Est. Hours | Depends On | Notes |
|---|------|-----------|------------|-------|
| G-01 | GitDetector + RunStateStore metadata wiring | 1 | C-02 (RunStateStore.get_metadata) | Detect git availability, auto-mode selection |
| G-02 | GitCommitGate stage (commit hash gate) | 0.5 | G-01 | Skip pipeline when HEAD unchanged |
| G-03 | GitDiffStage + GitChangeStore (diff --name-status) | 2 | G-01, C-04 (CacheFilterStage) | Parse diff, produce GitChange[]; CacheFilterStage consumes |
| G-04 | PATH_UPDATED lifecycle state + NodeCacheStore.handle_rename() | 1 | G-03, C-01 | New enum member, Kuzu source_file update, by_path reindex |

### 6.3 P1 — Parser Implementations (Independent — No Cache Dependency)

| # | Task | Est. Hours | Depends On | Notes |
|---|------|-----------|------------|-------|
| P-03 | PythonParser(CodeParser) template w/ hooks | 2 | P-01 (ABC — done) | Unblocked — can run in parallel with cache |
| P-04 | PlantUmlParser(DiagramParser) | 1 | P-01 | Unblocked |
| P-06 | GenericParser fallback | 0.5 | P-01 | Unblocked |

### 6.5 P2 — Documentation & Binding

| # | Task | Est. Hours | Depends On | Notes |
|---|------|-----------|------------|-------|
| P-13 | Stage Handoff Data Schemas Spec (payload contracts) | 1 | None | Deferred from P1 — document payload contracts between stages |
| P-16 | Resume Stratum documentation (Error_Handling, Concurrency_Model) | 2 | None | |
| P-17 | Phase 2: Bi-directional taxonomy↔content binding | 3 | C-05, P-03/04/06 | Blocked until cache wired + parsers done |
| LC-06 | SourceFileRegistry + deletion detection for content (deferred) | 1 | C-05 | Defers to P2 — requires file tracking state across runs |

### 6.6 P3 — Long-Term Extensions

| # | Task | Notes |
|---|------|-------|
| P-18 | Extended CodeParser strategies (AST, symbol-based) | Extend PythonParser |
| P-19 | Per-language parsers (JS, CPP) | Additional language support |
| P-20 | Alternative PDF parser (LiteParse) | Spatial layout option |
| P-21 | Combined Cypher + semantic query interface | Design + prototype |

### 6.7 Spec Documents Completed (for reference)

| # | File | Topic |
|---|------|-------|
| CM-01 | `Specs/Cache_Model/01_cache_data_categories_spec.md` | 6 cache categories — data model, match strategy, edge cases |
| CM-02 | `Specs/Cache_Model/02_cache_architecture_and_api_spec.md` | CacheManager, 6 stores, CacheFilterStage, CachedEmbeddingAdapter |
| CM-03 | `Specs/Cache_Model/03_cache_lifecycle_and_persistence_spec.md` | Memory budgets, seed/refresh/checkpoint, rebuild strategies |
| CM-04 | `Specs/Cache_Model/04_path_as_nodetype_analysis.md` | Path = NodeType.PATH, not standalone cache category |
| CM-05 | `Specs/Cache_Model/05_git_integration_analysis.md` | 3-level git integration, rename detection, fallback strategy |
| CM-06 | `Specs/Cache_Model/06_path_node_implementation_spec.md` | Path as NodeType implementation spec — completed |

### 6.8 Previously Completed (for reference)

| # | Task |
|---|------|
| P-01 | Parser(ABC) + ParsedArtifact dataclass |
| P-02 | MarkdownStructuredParser — prose, code, diagram, table blocks |
| P-07 | ParserRouter + ParsedContentCollector |
| P-08 | ParseAndCollectStage integrated into IngestionPipeline |
| P-10 | TaxonomyIngestionPipeline (design + implementation) |
| P-11 | Module refactor (pipeline.py → stages/ + pipelines/) |
| P-12 | Clean taxonomy_ingestion.py |
| LS-01 through LS-09 | Lifecycle State — Taxonomy Pipeline |
| LC-01 through LC-05 | Lifecycle State — Content Pipeline |

---

## 7. Key Design Principles Affirmed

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

---

## 8. Critical Action Items for Next Orchestrator

### Layer -1 — Taxonomy Core (COMPLETED)
- [x] **C-06**: PATH node type, AbsolutePath, RelativePath, ContentNode rename, relationship fixes

### Layer 0 — Foundation (no dependencies, can parallelize)
- [ ] **C-01**: Implement NodeCacheStore + HashCacheStore + EmbeddingCacheStore
- [ ] **C-02**: Implement NodeMetadataCacheStore + QueryCacheStore + RunStateStore
- [ ] **P-03**: Implement PythonParser template (independent of cache)
- [ ] **P-04**: Implement PlantUmlParser (independent of cache)
- [ ] **P-06**: Implement GenericParser fallback (independent of cache)

### Layer 1 — Cache Integration (depends on stores)
- [ ] **C-03**: Implement CacheManager orchestrator
- [ ] **C-04**: Implement CacheFilterStage
- [ ] **C-05**: Wire CacheFilterStage + CachedEmbeddingAdapter into both pipelines

### Layer 2 — Git Integration (depends on caches wired)
- [ ] **G-01**: Implement GitDetector
- [ ] **G-02**: Implement GitCommitGate stage
- [ ] **G-03**: Implement GitDiffStage + GitChangeStore
- [ ] **G-04**: Add PATH_UPDATED lifecycle state + handle_rename()

### Layer 3 — Documentation (independent)
- [ ] Define **P-13**: Pipeline payload contracts (Stage Handoff Data Schemas Spec)
- [ ] Resume Stratum documentation topics (Error_Handling, Concurrency_Model)
- [ ] Return to main project handoff at `.development_State_Tasks/Orchestrator_State_Handoff_Reports/handoff_v1.0.md` after adapters pipeline is complete

## 9. Completed After Specs — Taxonomy Restructure

| # | Task | Files | Status |
|---|------|-------|--------|
| C-06 | PATH node type, AbsolutePath, RelativePath, ContentNode rename | taxonomy/core.py, taxonomy/main.py | ✅ |
| D-01 | Docs updated: FileNode→ContentNode, Path-as-primary rewrite | docs/System_Entities/*.md | ✅ |

(End of file)
