# Architecture Overview

## High-Level Architecture

Stratum is a layered pipeline engine that transforms filesystem trees into property graphs with vector embeddings. It operates in three distinct pipeline modes (Path, Content, Taxonomy) and exposes a unified query interface via CLI (`click`) and MCP (`FastMCP`).

```
                          +-----------+
                          |   User /  |
                          |   Agent   |
                          +-----+-----+
                                |
                    +-----------+-----------+
                    |                       |
            +-------v----+          +-------v----+
            |  CLI       |          |  MCP       |
            |  (click)   |          |  (FastMCP) |
            |  63 cmds   |          |  31 tools  |
            +-----+------+          +-----+------+
                  |                       |
                  +-----------+-----------+
                              |
                     +--------v--------+
                     |  AdapterFactory |
                     +--------+--------+
                              |
          +-------------------+-------------------+
          |                   |                   |
  +-------v----+      +------v------+    +-------v------+
  | KuzuGraph  |      | ONNXEmbed   |    | FaissVector  |
  | Adapter    |      | dingAdapter |    | IndexAdapter |
  | (kuzu DB)  |      | (ONNX RT)   |    | (FAISS)      |
  +-----+------+      +------+------+    +------+-------+
        |                     |                  |
        |   +-----------------+                  |
        |   | Cache:                             |
        |   |  - NodeCacheStore                  |
        |   |  - HashCacheStore                  |
        |   |  - EmbeddingCacheStore             |
        |   |  - QueryCacheStore                 |
        |   |  - RunStateStore                   |
        |   +-----------------+                  |
        |                     |                  |
  +-----v---------------------v------------------v-----+
  |                 Pipeline Engine                      |
  |  +------------------+  +-------------------+         |
  |  | PathPipeline     |  | IngestionPipeline |         |
  |  | (scan -> filter  |  | (load -> parse -> |         |
  |  |  -> taxonomy ->  |  |  enrich -> embed  |         |
  |  |  enrich -> embed)|  |  -> store -> idx) |         |
  |  +------------------+  +-------------------+         |
  |  +----------------------+ +-------------------+      |
  |  | TaxonomyIngestion    | | SemanticPipeline   |     |
  |  | Pipeline             | | (query bridges)    |     |
  |  +----------------------+ +-------------------+      |
  +------------------------------------------------------+
```

## Component Responsibilities

| Component | Role |
|-----------|------|
| **CLI** (`cli/main.py`) | Click-based command-line interface, 17 groups, 63 leaf commands |
| **MCP Server** (`cli/mcp_server.py`) | FastMCP server exposing 31 tools for AI agent integration |
| **KuzuGraphAdapter** | Embedded Kuzu graph DB — node/rel CRUD, Cypher execution, transactions |
| **ONNXEmbeddingAdapter** | `multilingual-e5-small` via ONNX Runtime — mean-pool + normalize |
| **FaissVectorIndexAdapter** | FAISS index with IDMap, supports IP and L2 metrics |
| **CacheManager** | 6-store in-memory cache with disk checkpoint persistence |
| **DistributionReporter** | 8 pre-built aggregation reports against the Kuzu graph |
| **ContextRegistry** | CRUD for named context groupings with participant management |
| **SemanticRelationRegistry** | Relation type registration, add/remove, BFS path finding |
| **CombinedQuery** | Hybrid Cypher+semantic with intersect/union/rank merge modes |
| **BiDirectionalQuery** | Bridge queries between taxonomy and content nodes |

## Data Flow

### Path Pipeline (filesystem scan)

```
Filesystem Dir
      |
      v
 PathScanStage (os.scandir -> PathArtifact list)
      |
      v
 [CacheFilterStage] (classify paths: new/active/deleted)
      |
      v
 PathToTaxonomyStage (convert PathArtifacts -> Path/Folder/File/Layer nodes in Kuzu)
      |
      v
 [PathDescriptionGen] (query Kuzu -> description items)
      |
      v
 EnrichmentStage (prepend context/relation/layer metadata)
      |
      v
 EmbedStage (ONNX embed descriptions)
      |
      v
 PathEmbeddingPersistence (write embeddings back to node tables)
```

### Content Ingestion Pipeline

```
Source directory (or items array)
      |
      v
 [CacheFilterStage] (deduplicate by hash)
      |
      v
 LoaderStage (DiskFileLoader or DirectoryLoader)
      |
      v
 ParseAndCollectStage (ParserRouter -> Markdown/Python/PlantUML/etc.)
      |
      v
 EnrichmentStage (query Kuzu for context/relation metadata)
      |
      v
 EmbedStage (ONNX embed content text)
      |
      v
 GraphStorageStage (create/update nodes in Kuzu by artifact type)
      |
      v
 VectorIndexStage (add embeddings to FAISS)
```

### Taxonomy Ingestion Pipeline

```
TaxonomyGraph (Python object, loaded from source file)
      |
      v
 [CacheFilterStage] (deduplicate)
      |
      v
 TaxonomyLoadStage (convert TaxonomyGraph -> pipeline items)
      |
      v
 EnrichmentStage
      |
      v
 EmbedStage (ONNX embed name:description)
      |
      v
 [TaxonomyDiffStage] (diff against stored Kuzu state)
      |
      v
 TaxonomyGraphStorageStage (recreate schema OR incremental diff:
   1. TaxonomySchemaUnit (drop+recreate or skip)
   2. EnumPopulateUnit (NodeType/DomainType/RelationType/Status)
   3. TaxonomyNodeInsertUnit (upsert nodes)
   4. ClassifyUnit (has_node_type/domain/status edges)
   5. TaxonomyEdgeUnit (insert/delete/supersede edges))
      |
      v
 VectorIndexStage
```

## Pipeline Structure

### Stage Ordering Per Pipeline

```
PathPipeline:
  path_scan -> [cache_filter] -> path_to_taxonomy
    -> [path_description_gen -> enrichment -> embed -> path_embedding_persist]

IngestionPipeline:
  [cache_filter] -> [load] -> [parse_and_collect]
    -> enrichment -> embed -> graph_storage -> vector_index

TaxonomyIngestionPipeline:
  [cache_filter] -> [taxonomy_load]
    -> enrichment -> embed -> [taxonomy_diff]
    -> taxonomy_graph_storage -> vector_index
```

Brackets `[]` indicate optional stages (gated by constructor parameters).

## Key Design Decisions

1. **Embedded DB** — Kuzu runs in-process (no external server). The `KuzuGraphAdapter` wraps kuzu Python bindings with Cypher query execution.
2. **Dual-write for legacy** — The path pipeline writes both Path/Folder/File (new schema) and TaxonomyNode (legacy schema) for backward compatibility.
3. **Cache-first filtering** — CacheFilterStage classifies each scanned path as `new`, `active` (skip), `changed` (reprocess), or `deleted` (cascade removal).
4. **Layer abstraction** — Depth levels automatically become Layer nodes with file/folder counts and total size aggregates.
5. **Enrichment before embedding** — Structural metadata (context names, relation types, sibling names, layer details) is prepended to content text to produce semantically richer embeddings.
