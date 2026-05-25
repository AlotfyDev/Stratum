# Pending Tasks — Unified v1.0

Generated: 2026-05-22
Source: agenda_v5.0_adapters.csv + handoff_v6.0_adapters.md + codebase verification

## Summary

| Priority | Count | Est. Total Hours |
|----------|-------|-----------------|
| P2 | 4 | 9 |
| P3 | 6 | 11 |
| **Total** | **10** | **20** |

One agenda error identified: P-15 listed as pending but already implemented (superseded by P-04).

---

## Verified Pending Tasks

### 1. LC-06 — SourceFileRegistry + deletion detection
- **Priority:** P2
- **Est. Hours:** 1
- **Agenda status:** pending (v4.0: pending, v5.0: pending)
- **Codebase check:** No `SourceFileRegistry` class exists anywhere in the codebase. No file-tracking registry across runs. GitDiffStage handles git-tracked deletion detection only. Content pipeline has no persistent file state across runs — deletion is only detectable when re-scanning against a stored set.
- **Dependencies:** C-05, Phase 5 (lifecycle propagation + rename cascade)
- **Notes:** Deferred from P1. Requires a persistent registry that tracks which source files were seen in previous runs so deletion can be detected in incremental mode.

### 2. P-14 — PythonParser full AST-based strategies
- **Priority:** P3
- **Est. Hours:** 2
- **Agenda status:** pending (v4.0: pending, v5.0: pending)
- **Codebase check:** `adapters/parsers/code/python.py` (167 lines) implements P-03 (template w/ hooks) — basic AST extraction of docstrings, imports, classes, functions. However, the "multi-strategy" architecture (ASTParseStrategy, SymbolParseStrategy) does not exist. The current class is a single monolithic parser, not an extensible strategy framework.
- **Dependencies:** None
- **Notes:** P-03 (template) is complete. P-14 is the extension to pluggable strategies — design what the strategy interface looks like, extract current logic into strategies, add more (e.g., variable extraction, comprehension support).

### 3. P-15 — Complete PlantUmlParser implementation
- **Priority:** P3
- **Est. Hours:** 1
- **Agenda status:** pending (v4.0: pending, v5.0: pending) — **AGENDA ERROR**
- **Codebase check:** `adapters/parsers/diagram/plantuml.py` (192 lines) is a fully working implementation with diagram type detection, class/element extraction, relationship parsing, note extraction, and @startuml/@enduml block handling. This was completed as P-04 and the agenda notes even say "superseded by P-04".
- **Dependencies:** None
- **Recommendation:** Mark as **completed/superseded** — P-04 already delivers full PlantUML functionality. This is a duplicate tracking artifact.

### 4. P-17 — Bi-directional taxonomy↔content binding
- **Priority:** P2
- **Est. Hours:** 3
- **Agenda status:** pending (v4.0: pending, v5.0: pending)
- **Codebase check:** No code links taxonomy nodes to content nodes bidirectionally. The pipelines run independently — TaxonomyIngestionPipeline loads taxonomy nodes; IngestionPipeline loads content nodes. No cross-pipeline references or edges exist between them.
- **Dependencies:** C-05, P-03/04/06 (parser completeness), use case clarification needed
- **Notes:** Blocked until use case is clarified. The handoff notes "Phase 2" implying this is a second-phase feature. Consider: what should a bi-directional binding enable? Navigation from taxonomy→content nodes? Filtering content by taxonomy category?

### 5. P-18 — Extended CodeParser strategies (AST, symbol-based)
- **Priority:** P3
- **Est. Hours:** 2
- **Agenda status:** pending (v4.0: pending, v5.0: pending)
- **Codebase check:** No strategy classes exist beyond `PythonParser`. The `CodeParser` ABC in `adapters/parsers/__init__.py` is abstract — no extensions or strategy implementations.
- **Dependencies:** P-14 (the strategy framework it would extend)
- **Notes:** This is conceptually a superset of P-14. If P-14 defines the strategy interface, P-18 would add more strategy implementations (symbol-based, pattern-based, etc.). Could be merged with P-14.

### 6. P-19 — Per-language parsers (JS, CPP)
- **Priority:** P3
- **Est. Hours:** 2
- **Agenda status:** pending (v4.0: pending, v5.0: pending)
- **Codebase check:** No JavaScript or C++ parser files exist in `adapters/parsers/code/`. Only `python.py` exists.
- **Dependencies:** P-14, P-18 (strategy framework should be designed before adding language-specific parsers)
- **Notes:** New parsers should implement the `CodeParser` ABC. JS could use tree-sitter or esprima; CPP could use pycparser or libclang. Consider whether to use a common intermediate representation across languages.

### 7. P-20 — Alternative PDF parser (LiteParse)
- **Priority:** P3
- **Est. Hours:** 2
- **Agenda status:** pending (v4.0: pending, v5.0: pending)
- **Codebase check:** `adapters/parsers/pdf/liteparse.py` does **not exist** (FileNotFoundError). Only `docling.py` exists in `parsers/pdf/`.
- **Dependencies:** None
- **Notes:** P-05 (DoclingPDFParser stub) is complete. P-20 is an alternative lightweight PDF parser — potentially using PyMuPDF/fitz, pdfminer, or similar for spatial layout extraction without the Docling dependency.

### 8. P-21 — Combined Cypher + semantic query interface
- **Priority:** P3
- **Est. Hours:** 2
- **Agenda status:** pending (v4.0: pending, v5.0: pending)
- **Codebase check:** `adapters/pipelines/query.py` has a `SemanticPipeline` that chains `_QueryEmbedStage → _VectorSearchStage → _GraphRetrievalStage`. The graph retrieval uses simple Cypher (`MATCH (n:table) WHERE n.id IN $ids`). There is no combined hybrid query (Cypher + semantic scoring + graph traversal). The query is sequential: embed → vector search → look up IDs. No Cypher-only query path exists.
- **Dependencies:** None
- **Notes:** The basic query pipeline works for vector search with graph enrichment. P-21 would design and implement a true combined interface — e.g., Cypher queries that can embed sub-queries, or a unified query DSL that can mix graph pattern matching with semantic similarity scoring.

### 9. P-22 — Cross-pipeline integration test (Path→Content→Taxonomy)
- **Priority:** P2
- **Est. Hours:** 2
- **Agenda status:** pending (v4.0: pending, v5.0: pending)
- **Codebase check:** No integration test files exist. The only test file in the repo is `test_git_gate.py`. No test validates the round-trip through PathPipeline → IngestionPipeline → TaxonomyIngestionPipeline with shared cache state.
- **Dependencies:** All 5 gap phases completed (Phase 1–5)
- **Notes:** Now unblocked — all 5 gap phases are complete. Should test: PathPipeline scans → creates Path/Folder/File nodes; IngestionPipeline ingests content with lifecycle state; TaxonomyIngestionPipeline loads taxonomy with references; cache is consistent across all three. The handoff notes this as "Layer 0 — Testing & Error Handling (next priority)".

### 10. P-23 — Pipeline error recovery (retry, skip, abort)
- **Priority:** P2
- **Est. Hours:** 3
- **Agenda status:** pending (v4.0: pending, v5.0: pending)
- **Codebase check:** The `Pipeline` ABC (`adapters/pipeline.py`, 37 lines) has no error recovery. `Stage.execute()` and `Pipeline.run()` have no try/except wrapping, no retry logic, no skip/abort mechanism. The `try/except` blocks found in stages (`path_to_taxonomy.py`, `path_scan.py`, `graph_storage.py`, `taxonomy_diff.py`, `load.py`) are per-item resilience (column access errors, file I/O errors), not stage-level error recovery.
- **Dependencies:** All 5 gap phases (now complete). Specifically depends on multi-table writes (Path+Folder+File), 3 HAS_PATH rel tables, dual-write consistency, rename cascade partial failure, cache↔Kuzu lifecycle sync.
- **Notes:** NOW DEPENDENT per the handoff — error recovery must handle partial failures across multiple Kuzu tables. Design considerations: transaction wrappers around multi-table writes, retry with exponential backoff for transient failures, skip-and-continue vs abort on validation errors, audit log of skipped/aborted items.

### 11. G-05 — QueryCacheStore invalidation on model change
- **Priority:** P3
- **Est. Hours:** 1
- **Agenda status:** pending (v4.0: pending, v5.0: pending)
- **Codebase check:** `adapters/cache/_stores/query_store.py` (80 lines) has no `model_name` awareness. It caches purely by `query_key` with TTL-based expiry. If the embedding model changes, cached query results from the old model would be served until TTL expires. No invalidation trigger exists on model config change.
- **Dependencies:** None
- **Notes:** Fix options: (a) include `model_name` in the cache key, (b) add `invalidate_on_model_change` that clears the cache when `EmbeddingModelConfig` changes, (c) store model_name alongside each entry and check on lookup. The handoff notes "orphaned keys under old model_name".

---

## Agenda Errors Detected

| Task | Issue | Recommendation |
|------|-------|---------------|
| P-15 | Marked pending but already implemented as P-04 (superseded) | Change status to **completed** or remove duplicate entry |

---

## Missing Tasks (In Code but Not Tracked)

No untracked tasks found. All existing code artifacts are accounted for in the agenda or handoff. No TODO/FIXME comments exist in Python source files (the codebase has no code-level task markers).

---

## Task Dependency Graph

```
G-05 (P3)          — no dependencies
P-14 (P3)          — no dependencies
P-18 (P3)          → depends on P-14 (strategy interface)
P-19 (P3)          → depends on P-14, P-18 (strategy framework before language parsers)
P-20 (P3)          — no dependencies
P-21 (P3)          — no dependencies

LC-06 (P2)         → depends on C-05, Phase 5
P-17 (P2)          → blocked — use case clarification needed
P-22 (P2)          → depends on all 5 gap phases ✅ (now unblocked)
P-23 (P2)          → depends on all 5 gap phases ✅ (now unblocked)
```

## Recommended Execution Order

1. **P-22** (P2, 2hr) — cross-pipeline integration test — now unblocked, validates current architecture
2. **LC-06** (P2, 1hr) — SourceFileRegistry — enables deletion detection for content pipeline
3. **P-23** (P2, 3hr) — pipeline error recovery — production hardening, now unblocked
4. **G-05** (P3, 1hr) — QueryCacheStore invalidation — quick fix
5. **P-14** (P3, 2hr) — strategy framework design
6. **P-18** (P3, 2hr) — extended strategies
7. **P-19** (P3, 2hr) — language parsers
8. **P-20** (P3, 2hr) — LiteParse
9. **P-21** (P3, 2hr) — combined query interface
10. **P-17** (P2, 3hr) — bi-directional binding (blocked until use case clarified)
