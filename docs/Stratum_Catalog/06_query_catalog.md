# Queries & Registries

## CombinedQuery (`adapters/queries/combined.py`)

Hybrid Cypher + semantic search interface with three merge modes.

### Constructor

```python
cq = CombinedQuery(graph: GraphDBAdapter, vector_index: VectorIndexAdapter, embedder: EmbeddingAdapter)
```

### `query()`

```python
results = cq.query(
    cypher: str | None = None,       # Cypher structural query
    semantic: str | None = None,      # Natural language semantic query
    merge_mode: MergeMode = "intersect",  # intersect | union | rank
    limit: int = 20,
    cypher_params: dict | None = None
) -> list[CombinedQueryResult]
```

### Merge Modes

| Mode | Logic | Use Case |
|------|-------|----------|
| `intersect` | Return only nodes that match BOTH Cypher AND semantic | Strict filtering — must pass both structural and semantic criteria |
| `union` | Return all nodes from either Cypher or semantic (deduplicated) | Broad recall — get everything that matches either criterion |
| `rank` | Use Cypher for candidate set, semantic for ranking | Precision + relevance — narrow by structure, sort by meaning |

### Result Fields (`CombinedQueryResult`)

| Field | Type | Description |
|-------|------|-------------|
| `node_id` | str | Node identifier |
| `node_type` | str | Node table type |
| `name` | str | Node name |
| `path` | str | File system path |
| `semantic_score` | float | Normalized similarity score (0-1) |
| `cypher_match` | bool | Matched by Cypher query |
| `semantic_match` | bool | Matched by semantic search |

### Helper Functions

```python
from adapters.queries.combined import intersect_query, union_query, rank_query
results = intersect_query(graph, vi, embedder, "MATCH (f:File) RETURN f", "config files")
```

## BiDirectionalQuery (`adapters/queries/bidirectional.py`)

Bridge queries between TaxonomyNode and content nodes using the `:Path` node as intermediary.

### Constructor

```python
bq = BiDirectionalQuery(graph: GraphDBAdapter)
```

### Methods

#### `content_for_taxonomy(taxonomy_node_id: str) -> list[dict]`

Find all content nodes linked to a taxonomy node via its `source_file` or `path_hash`.

**Lookup chain**:
1. Fetch taxonomy node's `source_file` + `path_hash`
2. Try exact match, normalized path match, and path_hash-based Path node resolution
3. Query all discovered content tables for matching `source_path`

```python
results = bq.content_for_taxonomy("550e8400-e29b-...")
# [{ "taxonomy_name": "...", "path": "/src/main.py", "content_id": 12345, "content_table": "PythonClass", ... }]
```

#### `taxonomy_for_content(content_id: int, content_table: str) -> list[dict]`

Find taxonomy nodes linked to a content node.

**Lookup chain**:
1. Fetch content node's `source_path`
2. Compute path hash, find matching Path nodes
3. Query TaxonomyNode by `source_file` (exact + normalized) and `path_hash`

```python
results = bq.taxonomy_for_content(12345, "PythonClass")
# [{ "name": "...", "node_type": "...", "source_file": "...", "id": "..." }]
```

#### `full_path_context(path_str: str) -> dict`

Return all information for a filesystem path: Path node, File/Folder nodes, content nodes, taxonomy nodes.

```python
result = bq.full_path_context("/project/src/main.py")
# {
#   "path": [{ "id": "...", "path_str": "...", "path_hash": "...", "depth": 2 }],
#   "file_folder": [{ "file_id": "...", "file_name": "main.py", "folder_id": "...", ... }],
#   "content": [{ "content_id": 12345, "content_table": "PythonClass", ... }],
#   "taxonomy": [{ "name": "MainModule", "node_type": "class", ... }]
# }
```

#### `discover_content_tables() -> list[str]`

Auto-discover content tables by checking which tables have a `source_path` column via `CALL show_tables()`, excluding known system tables (`Path`, `Folder`, `File`, `Layer`, `TaxonomyNode`, `NodeType`, etc.).

## ContextRegistry (`adapters/registries/context_registry.py`)

CRUD for contexts — named groupings of related nodes.

### Constructor

```python
reg = ContextRegistry(graph: GraphDBAdapter)
```

### Methods

| Method | Signature | Description |
|--------|-----------|-------------|
| `create_context` | `(name, description, scope, tags, metadata) -> Context\|None` | Create by ID derived from name hash |
| `get_context` | `(context_id) -> Context\|None` | Get by ID |
| `get_context_by_name` | `(name) -> Context\|None` | Get by name |
| `update_context` | `(context_id, **kwargs) -> bool` | Update description/tags/metadata/scope/name/state |
| `delete_context` | `(context_id) -> bool` | Detach-delete context node |
| `list_contexts` | `() -> list[dict]` | All contexts ordered by created_at |
| `get_contexts_by_scope` | `(scope) -> list[dict]` | Filter by scope |

### Context Object Methods

| Method | Signature | Description |
|--------|-----------|-------------|
| `add_participant` | `(node_id, node_type, role) -> bool` | Add node to context via CONTEXT_HAS_* edge |
| `remove_participant` | `(node_id, node_type) -> bool` | Remove participant edge |
| `get_participants` | `() -> list[dict]` | All participants across all types |
| `get_participants_by_type` | `(node_type) -> list[dict]` | Filter by type |
| `add_relation` | `(rel_id) -> bool` | Add relation ID to context |
| `add_relation_from_registry` | `(sem_reg, rel_type, source_id, target_id, ...) -> str\|None` | Create relation via registry AND add to context |
| `get_relations` | `(sem_reg) -> list[dict]` | Fetch all relations by stored IDs |
| `remove_relation` | `(sem_reg, rel_id) -> bool` | Remove relation ID |

### Scope Types

| Scope | Meaning |
|-------|---------|
| `file` | Node-level grouping of files |
| `folder` | Groups files/folders by directory |
| `layer` | Groups at a specific depth level |
| `cross_layer` | Spans multiple depth levels |
| `domain` | Domain-specific grouping |
| `custom` | User-defined scope |

## SemanticRelationRegistry (`adapters/registries/semantic_registry.py`)

Global registry for semantic relations across all nodes.

### Methods

| Method | Signature | Description |
|--------|-----------|-------------|
| `register_relation_type` | `(name, from_type, to_type) -> str` | Create custom SEMANTIC_CUSTOM_* table or map to built-in tables |
| `add_relation` | `(rel_type, source_id, target_id, ...) -> str\|None` | Create relation, returns `"type:source:target"` ID |
| `remove_relation` | `(rel_type, source_id, target_id) -> bool` | Delete relation by type+IDs |
| `get_relations_from_node` | `(node_id) -> list[dict]` | Outbound relations across all tables |
| `get_relations_to_node` | `(node_id) -> list[dict]` | Inbound relations across all tables |
| `get_connected_nodes` | `(node_id) -> list[str]` | All connected node IDs |
| `get_relations_by_type` | `(rel_type) -> list[dict]` | All relations of a type |
| `get_relation` | `(relation_id) -> dict\|None` | Fetch single relation by compound ID |
| `find_path` | `(source_id, target_id, max_depth, rel_type) -> list\|None` | BFS path finding between two nodes |
| `reverse` | `(relation) -> dict` | Swap source/target, flip direction |
| `get_subgraph` | `(context) -> list[dict]` | Get relations scoped to a context |
| `get_for_file` | `(file_id) -> list[dict]` | All relations (in+out) for a file |

### Relation Type Registration

| FROM | TO | Table |
|------|----|-------|
| File | File | `SEMANTIC_RELATION` (built-in) |
| Folder | File | `SEMANTIC_CONTAINMENT` (built-in) |
| Any | Any | `SEMANTIC_CUSTOM_{NAME}` (auto-created) |

## NodeSemanticRegistry (`adapters/registries/node_semantic_registry.py`)

Per-node wrapper around `SemanticRelationRegistry`.

```python
nsr = NodeSemanticRegistry(global_registry, node_id="abc123", node_type="File")
outbound = nsr.get_outbound()
inbound = nsr.get_inbound()
nsr.add_relation("imports", "def456", confidence=0.95)
nsr.remove_relation("imports", "def456")
related = nsr.get_related_nodes()
count = nsr.count()
```

## DistributionReporter (`adapters/reports/distribution.py`)

8 pre-built aggregation reports against the Kuzu graph.

| Report | Method | Description | Columns |
|--------|--------|-------------|---------|
| Layer Summary | `layer_summary()` | Files, folders, total size per depth level | `level, name, file_count, folder_count, total_size` |
| Extension Distribution | `extension_distribution()` | File count and total size by extension | `extension, count, total_size` |
| Context Membership | `context_membership()` | Context names with participant counts | `context, files, folders, layers` |
| Depth Histogram | `depth_histogram()` | Number of paths at each depth | `depth, path_count` |
| Lifecycle Summary | `lifecycle_state_summary()` | Node counts by lifecycle_state per table | `node_type, state, count` |
| Layer x Extension | `layer_distribution_by_extension()` | Cross of layer level vs file extension | `layer_level, extension, count, total_size` |
| Folder Size Ranking | `folder_size_ranking(limit=10)` | Folders ranked by total file size | `folder_name, file_count, total_size` |
| Orphan Files | `orphan_files()` | Files with no parent folder | `name, extension, file_size` |

### Usage

```python
reporter = DistributionReporter(graph)
report = reporter.extension_distribution()
print(report.to_text())      # Formatted text table
print(report.rows)           # Raw data list[dict]
print(report.columns)        # Column names
all_reports = reporter.all_reports()  # dict[str, Report]
```
