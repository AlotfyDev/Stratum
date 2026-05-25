# Kuzu Schema & Data Model

## Node Tables (6)

### Path

| Column | Type | Default | Description |
|--------|------|---------|-------------|
| `id` | STRING | PK | UUID5(NAMESPACE_DNS, "path:{path_string}") |
| `path_str` | STRING | | Raw filesystem path |
| `path_hash` | STRING | | SHA256(normalized_path) |
| `absolute_path` | STRING | | Absolute filesystem path |
| `relative_path` | STRING | | Relative from entry point |
| `depth` | INT64 | | Directory depth (0 = entry point) |
| `lifecycle_state` | STRING | `'active'` | Lifecycle state |

### Folder

| Column | Type | Default | Description |
|--------|------|---------|-------------|
| `id` | STRING | PK | UUID5("folder:{path_hash}") |
| `name` | STRING | | Folder basename |
| `path_hash` | STRING | | Links to Path.path_hash |
| `is_entry_point` | BOOL | false | True if root of scan |
| `lifecycle_state` | STRING | `'active'` | Lifecycle state |
| `is_gitignored` | BOOL | false | Set by GitignoreStage |
| `embedding` | FLOAT[384] | | Vector embedding |

### File

| Column | Type | Default | Description |
|--------|------|---------|-------------|
| `id` | STRING | PK | UUID5("file:{path_hash}") |
| `name` | STRING | | File basename |
| `path_hash` | STRING | | Links to Path.path_hash |
| `extension` | STRING | | File extension (e.g. `.py`) |
| `file_size` | INT64 | | Bytes |
| `lifecycle_state` | STRING | `'active'` | Lifecycle state |
| `is_gitignored` | BOOL | false | Set by GitignoreStage |
| `modified_time` | INT64 | 0 | Last modified timestamp |
| `embedding` | FLOAT[384] | | Vector embedding |

### Layer

| Column | Type | Default | Description |
|--------|------|---------|-------------|
| `id` | STRING | PK | SHA256("layer:{depth}") |
| `name` | STRING | | "Layer {depth}" |
| `level` | INT64 | | Depth level number |
| `path_hash` | STRING | `''` | Aggregated path hash |
| `label` | STRING | `''` | `"level-{depth}"` |
| `file_count` | INT64 | 0 | Total files at this level |
| `folder_count` | INT64 | 0 | Total folders at this level |
| `total_size` | INT64 | 0 | Sum of file sizes |
| `lifecycle_state` | STRING | `'active'` | Lifecycle state |
| `embedding` | FLOAT[384] | | Vector embedding |

### Context

| Column | Type | Default | Description |
|--------|------|---------|-------------|
| `id` | STRING | PK | SHA256("context:{name}") |
| `name` | STRING | | Context name |
| `description` | STRING | `''` | Description |
| `scope` | STRING | `'custom'` | `file`, `folder`, `layer`, `cross_layer`, `domain`, `custom` |
| `tags` | STRING | `''` | Comma-separated tags |
| `metadata_json` | STRING | `'{}'` | Arbitrary JSON metadata |
| `created_at` | DOUBLE | | Unix timestamp |
| `lifecycle_state` | STRING | `'active'` | Lifecycle state |
| `relation_ids` | STRING | `'[]'` | JSON array of relation IDs |

### TaxonomyNode

| Column | Type | Default | Description |
|--------|------|---------|-------------|
| `id` | STRING | PK | UUID or path-derived ID |
| `uuid` | STRING | | Stable UUID |
| `name` | STRING | | Node name |
| `node_type` | STRING | | Type from NodeType enum |
| `domain` | STRING | | Domain from DomainType enum |
| `status` | STRING | | Status from Status enum |
| `description` | STRING | | Description |
| `source_file` | STRING | | Source file reference |
| `lifecycle_state` | STRING | `'active'` | Lifecycle state |
| `depth` | INT64 | | Depth in taxonomy tree |
| `extension` | STRING | | File extension |
| `path_hash` | STRING | | Links to Path |
| `file_size` | INT64 | | File size |
| `is_dir` | BOOL | | Is directory |
| `artifact_type` | STRING | | Artifact type |
| `parent_path` | STRING | | Parent path |
| `modified_time` | DOUBLE | | Last modified |
| `embedding` | FLOAT[384] | | Vector embedding (added by pipeline) |

## Relationship Tables (16+)

### Structural Hierarchy

| Table | FROM | TO | Properties | Description |
|-------|------|----|------------|-------------|
| `FILE_HAS_PATH` | File | Path | `{path_hash: STRING}` | File-to-path link |
| `FOLDER_HAS_PATH` | Folder | Path | `{path_hash: STRING}` | Folder-to-path link |
| `LAYER_HAS_PATH` | Layer | Path | `{}` | Layer-to-path link |
| `FOLDER_CONTAINS_FOLDER` | Folder | Folder | `{}` | Parent-child folder |
| `FOLDER_CONTAINS_FILE` | Folder | File | `{}` | Folder contains file |
| `FOLDER_SIBLING_OF` | Folder | Folder | `{}` | Same parent folder |
| `FILE_SIBLING_OF` | File | File | `{}` | Same parent folder |

### Semantic Relations

| Table | FROM | TO | Properties | Description |
|-------|------|----|------------|-------------|
| `SEMANTIC_RELATION` | File | File | `relation_type, direction, confidence, description, tags, metadata_json, source, context_id` | Generic File-File relation |
| `SEMANTIC_CONTAINMENT` | Folder | File | `relation_type, direction, confidence, description, tags, metadata_json, source, context_id` | Folder-File containment relation |

### Context Relations

| Table | FROM | TO | Properties |
|-------|------|----|------------|
| `CONTEXT_HAS_FILE` | Context | File | `{role, added_at, metadata_json}` |
| `CONTEXT_HAS_FOLDER` | Context | Folder | `{role, added_at, metadata_json}` |
| `CONTEXT_HAS_LAYER` | Context | Layer | `{role, added_at, metadata_json}` |
| `CONTEXT_HAS_PATH` | Context | Path | `{role, added_at, metadata_json}` |
| `CONTEXT_HAS_TAXONOMYNODE` | Context | TaxonomyNode | `{role, added_at, metadata_json}` |

### Taxonomy Enum/Classification Relations

| Table | FROM | TO | Properties |
|-------|------|----|------------|
| `has_node_type` | TaxonomyNode | NodeType | `{lifecycle_state}` |
| `has_domain` | TaxonomyNode | DomainType | `{lifecycle_state}` |
| `has_status` | TaxonomyNode | Status | `{lifecycle_state}` |

### Taxonomy Edge Relations

Each `RelationType` enum value becomes a rel table FROM TaxonomyNode TO TaxonomyNode:

`inherits`, `composes`, `depends_on`, `implements`, `registers`, `flows_to`, `triggers`, `invalidates`, `caches`, `persists`, `serializes`, `uses`, `groups`, `owned_by`, `contains`, `creates`, `associated_with`, `has_path`

Each has `{label: STRING, lifecycle_state: STRING}`.

### Content-Taxonomy Bridge

| Table | FROM | TO | Properties |
|-------|------|----|------------|
| `FILE_HAS_TAXONOMYNODE` | File | TaxonomyNode | `{}` |
| `FOLDER_HAS_TAXONOMYNODE` | Folder | TaxonomyNode | `{}` |

## Entity-Relationship Diagram

```
+--------+     FOLDER_SIBLING_OF     +--------+
| Folder |<------------------------->| Folder |
+--------+                           +--------+
    |          FOLDER_CONTAINS_FILE      |
    +------------------------------------+
    |                                     |
    v                                     v
+--------+     FILE_SIBLING_OF      +--------+
|  File  |<------------------------>|  File  |
+--------+                          +--------+
    |                                     |
    | FILE_HAS_PATH                       | FILE_HAS_PATH
    v                                     v
+--------+                          +--------+
|  Path  |                          |  Path  |
+--------+                          +--------+
    |                                     |
    | LAYER_HAS_PATH                      |
    v                                     |
+--------+                                |
| Layer  |<-------------------------------+
+--------+

+---------+
| Context |--CONTEXT_HAS_FILE---> File
|         |--CONTEXT_HAS_FOLDER--> Folder
|         |--CONTEXT_HAS_LAYER---> Layer
|         |--CONTEXT_HAS_PATH----> Path
|         |--CONTEXT_HAS_TAXONOMYNODE-> TaxonomyNode
+---------+

+-------------+
| TaxonomyNode |--has_node_type--> NodeType
|              |--has_domain-----> DomainType
|              |--has_status-----> Status
|              |--inherits-------> TaxonomyNode
|              |--depends_on-----> TaxonomyNode
|              |--composes-------> TaxonomyNode
|              |--... (18 edge types)
+-------------+

  File --FILE_HAS_TAXONOMYNODE--> TaxonomyNode
  Folder --FOLDER_HAS_TAXONOMYNODE--> TaxonomyNode

  File --SEMANTIC_RELATION--> File
  Folder --SEMANTIC_CONTAINMENT--> File
```

## Lifecycle States

All node tables use a `lifecycle_state` string column with these values:

| State | Meaning |
|-------|---------|
| `created` | Newly scanned/created in current pipeline run |
| `active` | Exists and unchanged |
| `updated` | Content or metadata changed |
| `renamed` | Path changed (detected via git rename detection) |
| `deprecated` | No longer relevant but kept for history |
| `deleted` | Removed from filesystem; marked in graph for cascade |
