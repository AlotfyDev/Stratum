# Adapter Catalog

## Interfaces

Defined in `adapters/interfaces.py` — three abstract base classes:

### EmbeddingAdapter

| Method/Property | Signature | Description |
|-----------------|-----------|-------------|
| `embed` | `(texts: list[str]) -> np.ndarray` | Batch embed texts. Returns float32 array `(N, dim)`. Passages prefixed with `"passage: "` |
| `embed_query` | `(text: str) -> np.ndarray` | Single query embedding. Returns float32 array `(dim,)`. Queries prefixed with `"query: "` |
| `dimension` | property `-> int` | Embedding vector dimension |
| `model_name` | property `-> str` | Model identifier |

### GraphDBAdapter

| Method | Signature | Description |
|--------|-----------|-------------|
| `create_node_table` | `(name, schema, pk)` | Create node table with `{col: type}` schema and primary key |
| `create_rel_table` | `(name, from_table, to_table, props)` | Create relationship table linking from→to with optional properties |
| `insert_node` | `(table, props)` | Insert node with property dict |
| `insert_rel` | `(table, from_key, to_key, props)` | Insert relationship between two nodes |
| `update_node` | `(table, id_val, props)` | Update node properties by primary key |
| `execute` | `(query, params?) -> list[dict]` | Execute Cypher query, return rows |
| `close` | `()` | Close connection |

### VectorIndexAdapter

| Method | Signature | Description |
|--------|-----------|-------------|
| `add` | `(vectors: np.ndarray, ids: list[int])` | Add vectors with IDs |
| `remove` | `(ids: list[int])` | Remove by IDs (no-op if missing) |
| `search` | `(query: np.ndarray, k: int) -> (list[int], list[float])` | k-NN search, returns (ids, distances) |
| `save` | `(path: str)` | Persist to disk |
| `load` | `(path: str)` | Load from disk |
| `size` | property `-> int` | Number of indexed vectors |

## Implementations

### KuzuGraphAdapter (`adapters/graph.py`)

Wraps `kuzu.Database` and `kuzu.Connection` (v0.11.3). Supports transactions via `begin()`/`commit()`/`rollback()` and context manager.

Key behavior:
- Executes `CREATE NODE TABLE` / `CREATE REL TABLE` DDL
- Insert uses `MATCH + CREATE` pattern for relationships
- `execute()` returns list of dicts via column names
- In-memory (`:memory:`) or persistent file-based DB

### ONNXEmbeddingAdapter (`adapters/embedding.py`)

Uses `multilingual-e5-small` via ONNX Runtime + HuggingFace `AutoTokenizer`:
- Passage prefix `"passage: "` for `embed()`
- Query prefix `"query: "` for `embed_query()`
- Mean-pooling + L2 normalization of last hidden state
- Max sequence length: 512 tokens
- Configurable via `EmbeddingModelConfig`

### FaissVectorIndexAdapter (`adapters/vector_index.py`)

Wraps FAISS with `IndexIDMap(IndexFlatIP)` or `IndexIDMap(IndexFlatL2)`:
- IP (inner product) or L2 distance metric
- `add_with_ids` for batch insert
- `remove_ids` for batch delete
- `search` returns raw FAISS output

### ZeroEmbedder (`cli/main.py`, `cli/mcp_server.py`)

Fallback stub when ONNX model unavailable:
- Returns zero vectors of dimension 384
- Used in CLI and MCP server as `ZeroEmbedder` class

## Factory

### AdapterFactory (`adapters/factory.py`)

| Method | Returns | Description |
|--------|---------|-------------|
| `create_embedding(model_dir?)` | `EmbeddingAdapter` | Creates `ONNXEmbeddingAdapter` with `EmbeddingModelConfig` |
| `create_graph(database_path)` | `GraphDBAdapter` | Creates `KuzuGraphAdapter` |
| `create_vector_index(dimension, metric)` | `VectorIndexAdapter` | Creates `FaissVectorIndexAdapter` |

## Pipelines

### PathPipeline (`adapters/pipelines/path.py`)

Scans a filesystem directory and creates Path/Folder/File/Layer nodes with optional embedding.

```python
pipeline = PathPipeline(graph, embedder, file_patterns, cache_manager, vector_index)
result = pipeline.run({"entry_point_path": "./src", "mode": "incremental"})
```

**Stages**: `path_scan` -> `[cache_filter]` -> `path_to_taxonomy` -> `[path_description_gen]` -> `[enrichment]` -> `[embed]` -> `[path_embedding_persist]`

### IngestionPipeline (`adapters/pipelines/content.py`)

Loads content from disk, parses, enriches, embeds, stores in Kuzu and FAISS.

```python
pipeline = IngestionPipeline(embedder, graph, vector_index, loader, router, mode)
result = pipeline.run(source="./docs")
```

**Stages**: `[cache_filter]` -> `[load]` -> `[parse_and_collect]` -> `enrichment` -> `embed` -> `graph_storage` -> `vector_index`

### TaxonomyIngestionPipeline (`adapters/pipelines/taxonomy.py`)

Ingests `TaxonomyGraph` objects into Kuzu with schema, enums, edges, and embeddings.

```python
pipeline = TaxonomyIngestionPipeline(embedder, graph, vector_index, loader, mode)
result = pipeline.run(source=tax_graph)
```

**Stages**: `[cache_filter]` -> `[taxonomy_load]` -> `enrichment` -> `embed` -> `[taxonomy_diff]` -> `taxonomy_graph_storage` -> `vector_index`

### SemanticPipeline

Defined in `adapters/pipelines/` (semantic pipelines use CombinedQuery and BiDirectionalQuery at the query layer rather than a distinct ingestion pipeline).

## Stages

### PathScanStage (`adapters/stages/path_scan.py`)

| | |
|---|---|
| **Purpose** | Scan filesystem using `os.scandir`, produce `PathArtifact` list |
| **Inputs** | `entry_point_path` (directory to scan) |
| **Outputs** | `path_artifacts` (list of `PathArtifact` dataclass), `path_count` |
| **Key class** | `PathScanner` — recursive scan with file extension filtering |
| **Artifact fields** | `parser_name`, `path_string`, `artifact_type`, `depth`, `extension`, `file_size`, `modified_time`, `parent_path`, `is_dir`, `path_hash` |

### CacheFilterStage (`adapters/cache/_stages/cache_filter.py`)

| | |
|---|---|
| **Purpose** | Classify scanned items as new/active/changed/deleted by comparing against cache |
| **Inputs** | `items` or `path_artifacts` |
| **Outputs** | `cache_classification` dict with `{new, active, changed, deleted, unknown, by_hash}`, `uncached_items`, `cache_hits` |
| **Dependencies** | `CacheManager` for NodeCacheStore and HashCacheStore lookups |
| **Filter modes** | `all` (checks nodes + hashes + embeddings), `nodes`, `hashes`, `embeddings` |

### PathToTaxonomyStage (`adapters/stages/path_to_taxonomy.py`)

| | |
|---|---|
| **Purpose** | Convert `PathArtifact` list into Kuzu nodes (Path, Folder, File, Layer, TaxonomyNode) with all structural relationships |
| **Inputs** | `path_artifacts`, `cache_classification` |
| **Outputs** | `path_taxonomy_metrics`, `path_nodes_count`, `path_deleted_count`, `path_content_ids_removed` |
| **Key class** | `PathToTaxonomyConverter` — converts artifacts, writes to Kuzu, creates hierarchy edges, sibling edges, layer nodes |
| **Side effects** | Handles deletions: marks nodes as `deleted`, cascades to content tables, removes from vector index, invalidates cache |

### LoaderStage (`adapters/stages/load.py`)

| | |
|---|---|
| **Purpose** | Load files from disk into the pipeline payload |
| **Inputs** | `source` directory path |
| **Outputs** | `items` list of dict with `{id, text, label, path, ext, content, raw, properties}` |
| **Loaders** | `DiskFileLoader` (glob pattern), `DirectoryLoader` (rglob *) |

### ParseAndCollectStage (`adapters/stages/parse.py`)

| | |
|---|---|
| **Purpose** | Route loaded items through parser pipeline, collect `ParsedArtifact` objects |
| **Inputs** | `items` with `ext`/`content` fields |
| **Outputs** | `artifacts` (sorted, deduplicated by source_path+line_span) |
| **Dependencies** | `ParserRouter` + `ParsedContentCollector` |

### EnrichmentStage (`adapters/stages/enrichment.py`)

| | |
|---|---|
| **Purpose** | Prepend structural metadata (context names, relation types, layer info, sibling names) to content text before embedding |
| **Inputs** | `items` or `artifacts` |
| **Outputs** | Enriched text with `[CONTEXTS: ...]`, `[RELATIONS: ...]`, `[LAYER: ...]`, `[SIBLINGS: ...]` prefixes |
| **Dependencies** | Kuzu graph connection for metadata queries |

### EmbedStage (`adapters/stages/embed.py`)

| | |
|---|---|
| **Purpose** | Generate vector embeddings for content text |
| **Inputs** | `items[n].text` or `artifacts[n].content` |
| **Outputs** | `embeddings` numpy array `(N, dim)` |

### GraphStorageStage (`adapters/stages/graph_storage.py`)

| | |
|---|---|
| **Purpose** | Store artifacts/items as nodes in Kuzu, keyed by dynamic table names |
| **Inputs** | `items` or `artifacts` + `embeddings` |
| **Outputs** | Nodes created/updated in Kuzu with embedding, lifecycle_state, source_path |
| **Mode** | `recreate` drops all tables first; `incremental` upserts by ID |

### VectorIndexStage (`adapters/stages/vector_index.py`)

| | |
|---|---|
| **Purpose** | Add/remove embeddings from the FAISS vector index |
| **Inputs** | `embeddings` + `items` or `artifacts` for IDs |
| **Outputs** | Vectors indexed in FAISS |

### TaxonomyLoadStage (`adapters/stages/taxonomy_load.py`)

| | |
|---|---|
| **Purpose** | Convert `TaxonomyGraph` into pipeline items |
| **Inputs** | `source: TaxonomyGraph` |
| **Outputs** | `items` list with `{id, uuid, name, description, text, label, source_file, node_type, domain, status}` |

### TaxonomyDiffStage (`adapters/stages/taxonomy_diff.py`)

| | |
|---|---|
| **Purpose** | Diff in-memory taxonomy vs stored Kuzu state to compute lifecycle states |
| **Inputs** | `taxonomy_graph` |
| **Outputs** | `node_lifecycle_states`, `edge_lifecycle_states` |
| **States** | Node: `created, active, updated, renamed, deprecated, deleted`. Edge: `created, active, superseded, deleted` |

### TaxonomyGraphStorageStage (`adapters/stages/taxonomy_graph_storage.py`)

| | |
|---|---|
| **Purpose** | Persist taxonomy schema, enums, nodes, classifications, and edges into Kuzu |
| **Sub-units** | `TaxonomySchemaUnit` (drop+recreate schema), `EnumPopulateUnit` (NodeType/DomainType/RelationType/Status), `TaxonomyNodeInsertUnit` (upsert nodes with embeddings), `ClassifyUnit` (has_node_type/domain/status edges), `TaxonomyEdgeUnit` (insert/delete/supersede edges) |

### GitignoreStage (`adapters/stages/git_sync.py`)

| | |
|---|---|
| **Purpose** | Parse `.gitignore` using `pathspec` library, mark `is_gitignored` on affected File/Folder nodes |
| **Dependencies** | `git rev-parse --show-toplevel` |
| **Outputs** | `gitignore_count`, `gitignore_patterns` |

### GitStageUntrackedStage (`adapters/stages/git_sync.py`)

| | |
|---|---|
| **Purpose** | Find Stratum-tracked files (lifecycle_state=created, not gitignored) not tracked by git, run `git add` |
| **Outputs** | `staged_count`, `staged_files` |

### GitCommitStage (`adapters/stages/git_sync.py`)

| | |
|---|---|
| **Purpose** | Commit staged changes or return notification with suggested message |
| **Outputs** | `commit_ready`, `commit_staged_files`, `commit_suggestion`, `commit_hash` |
| **Mode** | `auto_commit=True` runs `git commit` automatically |

### GitCommitGate (`adapters/cache/_stages/git_gate.py`)

| | |
|---|---|
| **Purpose** | Skip entire pipeline if git HEAD hasn't changed since last run |
| **Modes** | `off`, `commit_gate` (check HEAD), `diff` (gate + diff), `full` (gate + diff + everything) |
| **Outputs** | `git_skip_pipeline` (bool), `git_commit` |

### GitDiffStage (`adapters/cache/_stages/git_diff.py`)

| | |
|---|---|
| **Purpose** | Compute git diff with rename detection, handle cache renames |
| **Outputs** | `git_changes` list of `{change_type, path, old_path, similarity}` |
| **Side effects** | Updates NodeCacheStore with rename/cascade, flushes to Kuzu |

### FileSystemWatcherStage (`adapters/stages/watch.py`)

| | |
|---|---|
| **Purpose** | Watch a directory via `watchdog.Observer`, debounce events, trigger PathPipeline re-scans |
| **Modes** | `one-shot` (single scan), continuous (daemon thread) |
| **Outputs** | `event_count`, `new_paths`, `modified_paths`, `deleted_paths`, `pipeline_result` |

## Parsers

Defined in `adapters/parsers/`:

| Abstract Parser | Concrete Implementation | File |
|-----------------|------------------------|------|
| `MarkdownParser` | `MarkdownStructuredParser` | `parsers/markdown.py` |
| `CodeParser` | `PythonParser` | `parsers/code/` |
| `DiagramParser` | `PlantUmlParser` | `parsers/diagram/` |
| `PDFParser` | `DoclingPDFParser` | `parsers/pdf/` |
| `GenericParser` | `RawGenericParser` | `parsers/generic/` |
| `ParserRouter` | Routes items to parsers by extension | `parsers/router.py` |

All parsers produce `ParsedArtifact` dataclass instances with `{parser_name, content, artifact_type, line_span, metadata}`.
