# Taxonomy Migration Plan — Design Spec

## Scope

This document defines the phased migration from the monolithic `ingest_taxonomy()` function to the new `TaxonomyIngestionPipeline`. It covers backward compatibility, testing strategy, and removal schedule.

## Phase 1: Implement Pipeline (Keep Old Function)

**Goal:** Implement `TaxonomyIngestionPipeline` with all 4 stages. The old `ingest_taxonomy()` function continues to work unchanged.

**Delivery items:**
- `_TaxonomyLoadStage`, `_TaxonomyLoadUnit`
- `_TaxonomyGraphStorageStage` and its 5 units (Schema, EnumPopulate, NodeInsert, Classify, Edge)
- `TaxonomyIngestionPipeline` class combining all stages
- Reuse existing `_EmbedStage` and `_VectorIndexStage` (zero changes)
- Keep `ingest_taxonomy()` and `export_taxonomy_database()` as-is

**Validation:** End-to-end test comparing new pipeline output to old function output on the same `TaxonomyGraph` input. Both must produce identical Kuzu node/rel counts and FAISS index sizes.

## Phase 2: Refactor export_taxonomy_database()

**Goal:** Change `export_taxonomy_database()` to use `TaxonomyIngestionPipeline` internally.

**Before:**
```python
def export_taxonomy_database(output_dir, embedder, graph, vector_index):
    taxonomy = TaxonomyGraphBuilder.build()
    ingest_taxonomy(embedder, graph, vector_index, taxonomy)
    # ... export logic ...
```

**After:**
```python
def export_taxonomy_database(output_dir, embedder, graph, vector_index):
    taxonomy = TaxonomyGraphBuilder.build()
    pipeline = TaxonomyIngestionPipeline(embedder, graph, vector_index)
    result = pipeline.run(source=taxonomy)
    # ... export logic (uses result dict for reporting) ...
```

The function signature and behavior are preserved. Adapter instances are forwarded to the pipeline constructor so the same Kuzu DB and FAISS index are used.

## Phase 3: ingest_taxonomy() Deprecated Wrapper

**Goal:** Replace `ingest_taxonomy()` body with a call to `TaxonomyIngestionPipeline`, emitting a deprecation warning.

```python
def ingest_taxonomy(embedder, graph, vector_index, taxonomy) -> dict:
    import warnings
    warnings.warn(
        "ingest_taxonomy() is deprecated. Use TaxonomyIngestionPipeline.",
        DeprecationWarning, stacklevel=2,
    )
    loader = TaxonomyLoader()
    pipeline = TaxonomyIngestionPipeline(embedder, graph, vector_index, loader)
    return pipeline.run(source=taxonomy)
```

Callers see a single `DeprecationWarning` per invocation. No behavior change. Migration period: at least one minor version before Phase 4.

## Phase 4: Remove ingest_taxonomy()

**Goal:** Delete `ingest_taxonomy()` entirely. All callers must use `TaxonomyIngestionPipeline` directly.

**Affected files:**
- `taxonomy_ingestion.py`: remove `ingest_taxonomy()`, keep `TaxonomyIngestionPipeline` and all stage/unit classes
- Entry points (`__main__.py` or equivalent): update any remaining direct calls
- Test files: remove old function tests, keep pipeline tests

## Compatibility Strategy

| Concern | Strategy |
|---------|----------|
| Function signature | `ingest_taxonomy(embedder, graph, vector_index, taxonomy)` → wraps `TaxonomyIngestionPipeline(...).run(source=taxonomy)` |
| Return value | Both return `dict` with same keys (`nodes_created`, `edges_created`, etc.) |
| Kuzu database | Old function uses caller-provided connection. Pipeline receives the same adapter via constructor. |
| FAISS index | Adapter forwarded to pipeline — same index file is updated. Pipeline does NOT create its own instance when called from the wrapper. |
| Error behavior | Both raise exceptions on failure. No new error types introduced. |

## Testing Strategy

### Per-Stage Unit Tests

Each unit gets a standalone test using a fresh `:memory:` Kuzu DB:

| Test | Scope |
|------|-------|
| `test_schema_unit_creates_tables` | `_TaxonomySchemaUnit` — SHOW TABLES confirms all 24 tables exist |
| `test_schema_unit_idempotent` | Run schema unit twice — no errors on second run |
| `test_enum_populate_unit` | `_EnumPopulateUnit` — verify correct enum values and counts |
| `test_enum_populate_empty_graph` | Empty `TaxonomyGraph` — only `RelationType` (16) populated |
| `test_node_insert_unit` | `_TaxonomyNodeInsertUnit` — verify node rows with embeddings |
| `test_node_insert_zero` | Zero embeddings — verify zero-vector fallback |
| `test_classify_unit` | `_ClassifyUnit` — verify 3 classification rels per node |
| `test_edge_unit` | `_TaxonomyEdgeUnit` — verify all 16 edge types insertable |
| `test_edge_unit_filtered` | `node_types` filter — verify edges with missing endpoints skipped |
| `test_load_unit` | `_TaxonomyLoadUnit` — verify items list and taxonomy_graph in context |

### EmbedStage and VectorIndexStage (Existing Tests)

These stages are reused unchanged. Add taxonomy-specific smoke tests:

| Test | Scope |
|------|-------|
| `test_embed_stage_taxonomy_items` | Feed taxonomy item list, verify `(N, 384)` output shape |
| `test_vector_index_stage_taxonomy` | Feed taxonomy items + embeddings, verify index contains N vectors |

### End-to-End Comparison Test

```python
def test_taxonomy_pipeline_matches_old_function():
    taxonomy = sample_taxonomy_graph()
    embedder = ONNXEmbeddingAdapter()
    graph = KuzuGraphAdapter(":memory:")
    vector_index = FaissVectorIndexAdapter(dimension=384)

    # Old path
    old_result = ingest_taxonomy(embedder, graph, vector_index, taxonomy)

    # New path (fresh DB + index)
    graph2 = KuzuGraphAdapter(":memory:")
    vector_index2 = FaissVectorIndexAdapter(dimension=384)
    pipeline = TaxonomyIngestionPipeline(embedder, graph2, vector_index2)
    new_result = pipeline.run(source=taxonomy)

    assert old_result["nodes_created"] == new_result["nodes_created"]
    assert old_result["edges_created"] == new_result["edges_created"]
    assert old_result["vector_index_size"] == new_result["vector_index_size"]
```

### Edge Case Tests

| Test | Description |
|------|-------------|
| `test_empty_graph` | Empty `TaxonomyGraph` — schema created, no data ingested |
| `test_single_node` | Single node, no edges |
| `test_all_relation_types` | Graph with edges of all 16 relation types |
| `test_node_types_filter` | Filter to one node type — verify edges to other types skipped |
| `test_duplicate_run` | Run pipeline twice on same DB (with DROP) — no errors |

## Rollback Plan

If pipeline bugs are found after Phase 2:
1. Revert `export_taxonomy_database()` to call old `ingest_taxonomy()` directly
2. Keep pipeline code in tree for debugging
3. No data loss — Phase 1 kept both paths functional, so rollback is a single-line revert
