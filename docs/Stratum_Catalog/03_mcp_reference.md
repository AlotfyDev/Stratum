# MCP Server Reference

Server file: `cli/mcp_server.py` (788 lines). Built on `mcp.server.fastmcp.FastMCP`.

All tools return JSON with envelope:
```json
{ "success": true, "data": <result> }
{ "success": false, "error": "<message>" }
```

## Config/Status (2 tools)

### `stratum_status`

Get overall system status.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `db_path` | string | `:memory:` | Kuzu database path |
| `vector_index_path` | string\|null | None | FAISS index file path |

**Returns**: `{ "db", "vector_index", "graph_connected", "table_count", "vector_index_size", "embedder", "embedding_dimension" }`

### `execute_cypher`

Execute an arbitrary Cypher query.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `cypher` | string | required | Cypher query string |
| `db_path` | string | `:memory:` | Kuzu database path |

**Returns**: Array of row objects.

## Scan/Ingest (4 tools)

### `scan_path`

Scan a directory tree, create Path/Folder/File/Layer nodes in Kuzu.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `entry_point` | string | required | Directory to scan |
| `db_path` | string | `:memory:` | Kuzu database path |
| `patterns` | string | `""` | Comma-separated file extensions |
| `no_embed` | bool | `true` | Skip embedding generation |

### `ingest_content`

Ingest content files — load, parse, enrich, embed, store.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `source` | string\|null | None | Source directory |
| `items` | string\|null | None | JSON items array (bypasses loader) |
| `mode` | string | `incremental` | `recreate` or `incremental` |
| `db_path` | string | `:memory:` | Kuzu path |
| `vector_index_path` | string\|null | None | FAISS path |

### `ingest_taxonomy`

Ingest taxonomy graph — TaxonomyNode + enum + edge tables.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `source` | string\|null | None | Taxonomy source file |
| `mode` | string | `recreate` | `recreate` or `incremental` |
| `db_path` | string | `:memory:` | Kuzu path |
| `vector_index_path` | string\|null | None | FAISS path |

### `stratum_init`

Initialize a Stratum project — create all node/rel tables and empty FAISS index.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `db` | string | `./stratum.db` | Kuzu database path |
| `vector_dimension` | int | 384 | Embedding dimension |
| `vector_metric` | string | `ip` | `ip` or `l2` |
| `checkpoint` | string | `./cache_checkpoint` | Cache checkpoint directory |

## Query (6 tools)

### `combined_query`

Hybrid Cypher + semantic search with merge modes.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `cypher` | string\|null | None | Cypher structural query |
| `semantic` | string\|null | None | Natural language query |
| `mode` | string | `intersect` | `intersect`, `union`, or `rank` |
| `limit` | int | 20 | Max results |
| `db_path` | string | `:memory:` | Kuzu path |
| `vector_index_path` | string\|null | None | FAISS path |

### `semantic_query`

Embed a natural-language query and search the vector index.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `text` | string | required | Natural language query |
| `k` | int | 5 | Number of neighbors |
| `db_path` | string | `:memory:` | Kuzu path |
| `vector_index_path` | string\|null | None | FAISS path |

**Returns**: `{ "query": "...", "results": [{ "index": int, "distance": float }] }`

### `content_for_taxonomy`

Find content nodes linked to a taxonomy node.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `taxonomy_node_id` | string | required | Taxonomy node ID |
| `db_path` | string | `:memory:` | Kuzu path |

### `taxonomy_for_content`

Find taxonomy nodes linked to a content node.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `content_id` | int | required | Content node ID |
| `content_table` | string | required | Content node table name |
| `db_path` | string | `:memory:` | Kuzu path |

### `full_path_context`

Return all info (Path, File/Folder, content, taxonomy) for a path.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `path_str` | string | required | File system path |
| `db_path` | string | `:memory:` | Kuzu path |

**Returns**: `{ "path": [...], "file_folder": [...], "content": [...], "taxonomy": [...] }`

### `discover_content_tables`

Auto-discover content node tables via `CALL show_tables()`.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `db_path` | string | `:memory:` | Kuzu path |

## Context CRUD (7 tools)

### `context_create`

Create a new context — a named grouping of related nodes.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `name` | string | required | Context name |
| `description` | string | `""` | Description |
| `scope` | string | `custom` | `file`, `folder`, `layer`, `cross_layer`, `domain`, `custom` |
| `tags` | string | `""` | Comma-separated tags |
| `db_path` | string | `:memory:` | Kuzu path |

**Returns**: `{ "id": "...", "name": "...", "description": "...", "scope": "...", "tags": [...], "metadata": {} }`

### `context_get`

Get a context by ID or name.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `id_or_name` | string | required | Context ID or name |
| `db_path` | string | `:memory:` | Kuzu path |

### `context_list`

List all contexts, optionally filtered by scope.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `scope` | string\|null | None | Filter by scope |
| `db_path` | string | `:memory:` | Kuzu path |

### `context_delete`

Delete a context by ID.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `context_id` | string | required | Context ID |
| `db_path` | string | `:memory:` | Kuzu path |

**Returns**: `{ "deleted": true }`

### `context_add_participant`

Add a participant node to a context.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `context_id` | string | required | Context ID |
| `node_id` | string | required | Node ID |
| `node_type` | string | `File` | `File`, `Folder`, `Layer`, `Path`, `TaxonomyNode` |
| `role` | string | `""` | Optional role |
| `db_path` | string | `:memory:` | Kuzu path |

**Returns**: `{ "added": true }`

### `context_remove_participant`

Remove a participant node from a context.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `context_id` | string | required | Context ID |
| `node_id` | string | required | Node ID |
| `node_type` | string | `File` | Participant type |
| `db_path` | string | `:memory:` | Kuzu path |

**Returns**: `{ "removed": true }`

### `context_participants`

List participants of a context.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `context_id` | string | required | Context ID |
| `node_type` | string\|null | None | Filter by node type |
| `db_path` | string | `:memory:` | Kuzu path |

## Semantic Relations (8 tools)

### `relation_add`

Create a semantic relation between two nodes.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `rel_type` | string | required | Relation type name |
| `source_id` | string | required | Source node ID |
| `target_id` | string | required | Target node ID |
| `source_type` | string | `File` | Source node type |
| `target_type` | string | `File` | Target node type |
| `direction` | string | `outbound` | `outbound` or `inbound` |
| `confidence` | float | 1.0 | Confidence score |
| `description` | string | `""` | Description |
| `db_path` | string | `:memory:` | Kuzu path |

**Returns**: `{ "relation_id": "type:source:target" }`

### `relation_remove`

Remove a semantic relation.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `rel_type` | string | required | Relation type |
| `source_id` | string | required | Source node ID |
| `target_id` | string | required | Target node ID |
| `db_path` | string | `:memory:` | Kuzu path |

**Returns**: `{ "removed": true }`

### `relation_register_type`

Register a custom semantic relation type.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `name` | string | required | Type name |
| `from_type` | string | `File` | Source node type |
| `to_type` | string | `File` | Target node type |
| `db_path` | string | `:memory:` | Kuzu path |

**Returns**: `{ "name": "...", "table": "SEMANTIC_CUSTOM_..." }`

### `relation_from_node`

List outbound semantic relations from a node.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `node_id` | string | required | Node ID |
| `db_path` | string | `:memory:` | Kuzu path |

### `relation_to_node`

List inbound semantic relations to a node.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `node_id` | string | required | Node ID |
| `db_path` | string | `:memory:` | Kuzu path |

### `relation_by_type`

List all semantic relations of a given type.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `rel_type` | string | required | Relation type |
| `db_path` | string | `:memory:` | Kuzu path |

### `relation_connected`

List all nodes connected (inbound or outbound) to a node.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `node_id` | string | required | Node ID |
| `db_path` | string | `:memory:` | Kuzu path |

### `relation_find_path`

Find a semantic path between two nodes using BFS.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `source_id` | string | required | Source node ID |
| `target_id` | string | required | Target node ID |
| `max_depth` | int | 10 | Max BFS depth |
| `rel_type` | string\|null | None | Filter by relation type |
| `db_path` | string | `:memory:` | Kuzu path |

**Returns**: `{ "path": ["node1", "node2", "node3"] }`

## Reports (2 tools)

### `report_generate`

Generate a distribution report.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `report_name` | string | required | One of 8 report names |
| `limit` | int | 10 | Max rows (for folder-ranking) |
| `db_path` | string | `:memory:` | Kuzu path |

**Returns**: `{ "title": "...", "columns": [...], "rows": [...] }`

### `report_all`

Run ALL 8 distribution reports at once.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `db_path` | string | `:memory:` | Kuzu path |

**Returns**: `{ "layer_summary": {...}, "extension_distribution": {...}, ... }`

## Git (2 tools)

### `git_sync`

End-to-end git sync: gitignore -> stage untracked -> commit.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `git_root` | string\|null | None | Git repo root (auto-detect) |
| `auto_commit` | bool | false | Auto-commit staged files |
| `message` | string\|null | None | Commit message |
| `db_path` | string | `:memory:` | Kuzu path |

### `git_status`

Show git status from the Stratum bridge.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `git_root` | string\|null | None | Git repo root |

**Returns**: `{ "git_root": "...", "output": "..." }`

## Complete MCP Tool Inventory

| # | Tool | Category |
|---|------|----------|
| 1 | `stratum_status` | Config/Status |
| 2 | `execute_cypher` | Config/Status |
| 3 | `scan_path` | Scan/Ingest |
| 4 | `ingest_content` | Scan/Ingest |
| 5 | `ingest_taxonomy` | Scan/Ingest |
| 6 | `stratum_init` | Scan/Ingest |
| 7 | `combined_query` | Query |
| 8 | `semantic_query` | Query |
| 9 | `content_for_taxonomy` | Query |
| 10 | `taxonomy_for_content` | Query |
| 11 | `full_path_context` | Query |
| 12 | `discover_content_tables` | Query |
| 13 | `context_create` | Context CRUD |
| 14 | `context_get` | Context CRUD |
| 15 | `context_list` | Context CRUD |
| 16 | `context_delete` | Context CRUD |
| 17 | `context_add_participant` | Context CRUD |
| 18 | `context_remove_participant` | Context CRUD |
| 19 | `context_participants` | Context CRUD |
| 20 | `relation_add` | Semantic Relations |
| 21 | `relation_remove` | Semantic Relations |
| 22 | `relation_register_type` | Semantic Relations |
| 23 | `relation_from_node` | Semantic Relations |
| 24 | `relation_to_node` | Semantic Relations |
| 25 | `relation_by_type` | Semantic Relations |
| 26 | `relation_connected` | Semantic Relations |
| 27 | `relation_find_path` | Semantic Relations |
| 28 | `report_generate` | Reports |
| 29 | `report_all` | Reports |
| 30 | `git_sync` | Git |
| 31 | `git_status` | Git |
