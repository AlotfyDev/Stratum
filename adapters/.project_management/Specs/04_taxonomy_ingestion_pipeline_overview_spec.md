# Taxonomy Ingestion Pipeline — Overview

## Problem

The codebase has two parallel feeding paths with incompatible architectures:

| Path | Entry | Output | Pattern |
|------|-------|--------|---------|
| **Document** | `DiskFileLoader` → `ParserRouter` → `EmbedStage` → `GraphStorageStage` → `VectorIndexStage` | Per-artifact-type Kuzu tables. Flat. No relationships. | `Pipeline` ABC |
| **Taxonomy** | `ingest_taxonomy()` — monolithic function called directly from `__main__` or `export_taxonomy_database()` | `TaxonomyNode` + 4 enum tables + 19 rel tables. Rich structure. | None (free function) |

The taxonomy path works but lives outside the Pipeline framework. It duplicates lifecycle logic (embedding batching, Kuzu schema setup, FAISS index management) already handled by `Pipeline`.

## Corrected Architecture

Previous design assumed shared adapters between pipelines. This spec corrects that:

- **Separate storage per pipeline**: `TaxonomyIngestionPipeline` writes to its own Kuzu database and its own FAISS index — completely independent from `IngestionPipeline`. No shared tables, no shared index files, no shared adapter instances.
- **Sequential execution**: Taxonomy ingestion runs FIRST. Content ingestion runs SECOND. Not parallel. This ensures taxonomy entities exist as reference targets before documents are processed.
- **No cross-pipeline binding**: Bi-directional binding between taxonomy nodes and content artifacts is deferred to Phase 2. This spec is Phase 1 only.
- **Status tracking**: Both taxonomy nodes (`Status` enum table, `has_status` rel) and content artifacts will have status fields. This spec covers the taxonomy status infrastructure.
- **Multi-part IDs**: Taxonomy nodes use sequential `INT64` IDs (`1, 2, 3, ...`). Content artifacts will use compound IDs in a later phase.

## Pipeline Architecture

```
TaxonomyIngestionPipeline (OWN Kuzu DB, OWN FAISS index)
  ├── Stage 1: TaxonomyLoadStage     (new — loader spec)
  ├── Stage 2: EmbedStage            (reused from pipeline.py; embedding spec)
  ├── Stage 3: TaxonomyGraphStorageStage (new — 5 units; graph storage spec)
  └── Stage 4: VectorIndexStage      (reused from pipeline.py; embedding spec)
```

Each stage receives adapter references via constructor injection (same pattern as `IngestionPipeline`).

## Stage Overview

### Stage 1: TaxonomyLoadStage
- Loader: `TaxonomyLoader` (enhanced to expose uuid, name, description, source_file, node_type, domain, status as top-level fields)
- Unit: `_TaxonomyLoadUnit`
- Input: optional `TaxonomyGraph` source
- Output: `context["items"]` (flat item dicts), `context["taxonomy_graph"]` (full graph ref for edge access)

### Stage 2: EmbedStage (reuse)
- Class: `_EmbedStage` from `pipeline.py` — unchanged
- Reads `context["items"]`, extracts item `"text"` fields, batch-embeds via `EmbeddingAdapter.embed()`
- Stores result in `context["embeddings"]` as `np.ndarray` of shape `(N, dim)`

### Stage 3: TaxonomyGraphStorageStage (new)
- 5 sequential units executed in order:
  1. `_TaxonomySchemaUnit` — DDL: drop + create all 24 tables
  2. `_EnumPopulateUnit` — insert 4 enum tables (NodeType, DomainType, RelationType, Status)
  3. `_TaxonomyNodeInsertUnit` — batch-insert TaxonomyNode rows with embeddings
  4. `_ClassifyUnit` — create has_node_type / has_domain / has_status rels
  5. `_TaxonomyEdgeUnit` — create all 16 typed edge rels

### Stage 4: VectorIndexStage (reuse)
- Class: `_VectorIndexStage` from `pipeline.py` — unchanged
- Reads `context["embeddings"]` and `context["items"]`, produces taxonomy FAISS index
- Uses own `FaissVectorIndexAdapter` — separate from document index

## Context Contract

| Key | Type | Set by | Description |
|-----|------|--------|-------------|
| `source` | `TaxonomyGraph` (optional) | Caller | Input taxonomy graph |
| `items` | `list[dict]` | TaxonomyLoadStage | Flat item dicts for embedding + node insert |
| `taxonomy_graph` | `TaxonomyGraph` | TaxonomyLoadStage | Full graph ref (edges, enum values) |
| `embeddings` | `np.ndarray` | EmbedStage | `(N, dim)` float32 embedding vectors |
| `schema_created` | `bool` | SchemaUnit | Whether DDL ran |
| `enum_counts` | `dict[str, int]` | EnumPopulateUnit | Per-table enum value counts |
| `uuid_to_int` | `dict[UUID, int]` | NodeInsertUnit | UUID → sequential int mapping |
| `nodes_inserted` | `int` | NodeInsertUnit | Node rows created |
| `classifications_created` | `int` | ClassifyUnit | Enum rels created |
| `edges_inserted` | `int` | EdgeUnit | Edge rels created |

## Pipeline Class

```python
class TaxonomyIngestionPipeline(Pipeline):
    """Pipeline for ingesting taxonomy graphs into Kuzu + FAISS.

    Own Kuzu DB, own FAISS index — completely separate from IngestionPipeline.
    """

    def __init__(
        self,
        embedder: EmbeddingAdapter,
        graph: GraphDBAdapter,
        vector_index: VectorIndexAdapter,
        loader: TaxonomyLoader | None = None,
        dimension: int = 384,
    ) -> None:
        stages = []
        if loader is not None:
            stages.append(_TaxonomyLoadStage(loader))
        stages += [
            _EmbedStage(embedder),
            _TaxonomyGraphStorageStage(graph, dimension),
            _VectorIndexStage(vector_index),
        ]
        super().__init__(stages)

    def run(self, source: TaxonomyGraph | None = None, /) -> dict:
        context: dict = {}
        if source is not None:
            context["source"] = source
        for stage in self.stages:
            context = stage.execute(context)
        items = context.get("items", [])
        return {
            "items_processed": len(items),
            "nodes_created": context.get("nodes_inserted", 0),
            "edges_created": context.get("edges_inserted", 0),
            "enum_tables_created": sum(context.get("enum_counts", {}).values()),
            "vector_index_size": context.get("vector_index_size", 0),
        }
```

## Migration Plan (Overview)

| Phase | What | When |
|-------|------|------|
| 1 | Implement `TaxonomyIngestionPipeline` with all 4 stages. Old `ingest_taxonomy()` unchanged. | Now |
| 2 | Refactor `export_taxonomy_database()` to use new pipeline | After Phase 1 |
| 3 | `ingest_taxonomy()` becomes deprecated wrapper calling pipeline | After Phase 2 |
| 4 | Remove `ingest_taxonomy()` entirely | Future major version |

## Deferred to Phase 2

- Bi-directional binding between taxonomy nodes and content artifacts
- Shared queries across taxonomy and document Kuzu databases
- Cross-pipeline enrichment (SemanticPipeline)
- Compound IDs for content artifacts
