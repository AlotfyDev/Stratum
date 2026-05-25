# Stratum — Spec vs Codebase Compatibility Matrix v1.0

> Generated: 2026-05-22  
> Scope: File_System_Layered_Graph spec docs vs current codebase implementation  
> Purpose: Identify gaps blocking P-21 (Query Pipeline) implementation

---

## A. Entity Coverage Matrix

| Entity | Spec File | Attrs/Columns Defined | Actual Code Status | Gap? |
|--------|-----------|----------------------|--------------------|------|
| **Layer** | 03_layer_entity.md | depth, name, file_count, folder_count, total_size, node_ids, insights, version, state, last_modified | Kuzu `Layer` table exists (`id, name, path_hash, level, label, lifecycle_state`) — NEVER populated by any pipeline | ❌ |
| **FileSystemNode** | 04_node_types.md | id, name, depth, parent_id, children_ids, sibling_ids, semantic_relations, version, state, last_modified | No Pydantic class in codebase. Attributes partially exist as Kuzu columns on Path/Folder/File/TaxonomyNode tables | 🟡 |
| **ContentNode** | 04_node_types.md | size, extension, modified_time, created_time, accessed_time, content, (inherits FileSystemNode) | Kuzu `File` table (`id, name, path_hash, file_size, extension, modified_time, lifecycle_state`). No `created_time`, `accessed_time`, or `content` columns. | 🟡 |
| **FolderNode** | 04_node_types.md | file_children, folder_children, (inherits FileSystemNode) | Kuzu `Folder` table (`id, name, path_hash, is_entry_point, lifecycle_state`). No `file_children`/`folder_children` columns. | 🟡 |
| **StartingPointNode** | 04_node_types.md | depth=0(frozen), original_name, normalize_path(), resolve_relative(), (inherits FolderNode) | No dedicated Kuzu table or Pydantic class. Handled as `is_entry_point: true` boolean on `Folder` node. | 🟡 |
| **Path** (AbsolutePath) | 20_path_entity.md | value, platform, depth, pure_path | Kuzu `Path` table (`id, path_str, path_hash, absolute_path, relative_path, depth`). No `platform` column. Uses `path_hash` foreign key pattern. | 🟡 |
| **Path** (RelativePath) | 20_path_entity.md | folders, depth | Not a separate node. `relative_path` stored as STRING column on `Path` table. | 🟡 |
| **ContentBase** | 06_content_component.md | file_id, raw_data, content_hash, content_size, mime_type, embedding_id, abstract methods | No Pydantic class. Content stored in dynamic Kuzu tables (`id, text, artifact_type, label, embedding, lifecycle_state, source_path`). | 🟡 |
| **TextContent** | 06_content_component.md | encoding, text_content, line_count | No Pydantic class. All content unified into generic `text` STRING column in Kuzu. | ❌ |
| **CodeContent** | 06_content_component.md | encoding, text_content, line_count, language, has_syntax_errors, imports, functions | No Pydantic class. Parsers exist in `adapters/parsers/code/` but output as generic artifacts. | ❌ |
| **MarkupContent** | 06_content_component.md | encoding, text_content, markup_type, is_well_formed, root_tag | No Pydantic class. | ❌ |
| **DataContent** | 06_content_component.md | data_format, row_count, column_count, columns, schema | No Pydantic class. | ❌ |
| **BinaryContent** | 06_content_component.md | is_executable, magic_bytes | No Pydantic class. | ❌ |
| **ImageContent** | 06_content_component.md | width, height, color_mode, has_alpha | No Pydantic class. | ❌ |
| **ContentFactory** | 06_content_component.md | create(), register() | Not implemented. | ❌ |
| **SemanticRelation** | 05_semantic_relations.md | id, relation_type, source_id, target_id, direction, confidence, description, tags, metadata | Not implemented as Kuzu table. The codebase's `RelationType` enum and `TaxonomyEdge` serve a different purpose (architectural taxonomy). | ❌ |
| **NodeSemanticRegistry** | 05_semantic_relations.md | node_id, outbound, inbound | Not implemented. | ❌ |
| **SemanticRelationRegistry** | 05_semantic_relations.md | relations, type_index, source_index, target_index | Not implemented. | ❌ |
| **Context** | 08_context_system.md | id, name, description, scope, participants, semantic_relations, tags, metadata | Not implemented. | ❌ |
| **ContextRegistry** | 08_context_system.md | contexts, name_index | Not implemented. | ❌ |
| **Embedding** | 09_embeddings.md | id, source_file_id, vector, model, dimensions, similarity_metric, content_hash, created_at | No Kuzu table. In-memory embedding cache exists (`EmbeddingCacheEntry`). Vectors stored in FAISS index. | 🟡 |
| **EmbeddingRegistry** | 09_embeddings.md | embeddings, file_id_index, similarity queries | No codebase equivalent. FAISS vector index provides `search()` instead. | 🟡 |
| **FileSystemRegistry** | 07_registry.md | nodes, layers, starting_point, content_nodes, folder_nodes, semantic_relations, contexts | No Pydantic class. Replaced by Kuzu graph + CacheManager + store pattern. | 🟡 |
| **VersionedMixin** | 02_data_structures_enums.md | version, state, last_modified, bump_version(), mark_state() | Not implemented as MIXIN. `lifecycle_state` STRING column used instead. Version tracking by timestamp only. | 🟡 |

---

## B. Node Type Enum Comparison

### Spec-defined File System Node Types (from 04_node_types.md)
| Node Type (Spec) | Intended Meaning | Codebase Equivalent | Match? |
|-----------------|-----------------|-------------------|--------|
| `ContentNode` | File with content metadata | Kuzu `File` table | 🟡 |
| `FolderNode` | Directory with children | Kuzu `Folder` table | 🟡 |
| `StartingPointNode` | Root folder (depth=0) | `is_entry_point` BOOL on `Folder` | 🟡 |
| `Path` | First-class path entity | Kuzu `Path` table + `HAS_PATH` rel | ✅ |

### Codebase NodeType Enum (taxonomy/core.py) — Architectural Taxonomy
| NodeType Value | Used For | In Spec? |
|--------------|---------|---------|
| `CLASS` | Concrete implementation classes | 📝 |
| `ABSTRACT_CLASS` | Abstract base classes | 📝 |
| `ENUM` | Enum types | 📝 |
| `MIXIN` | Mixin/trait patterns | 📝 |
| `REGISTRY` | Registry pattern | 📝 |
| `COMPONENT` | Composable component | 🔴 |
| `FACTORY` | Factory pattern | 📝 |
| `PIPELINE` | Pipeline concept | 📝 |
| `STAGE` | Pipeline stage | 🔴 |
| `STAGE_CONTRACT` | Stage interface contract | 🔴 |
| `ADAPTER` | Adapter/provider | 📝 |
| `CONFIG` | Configuration model | 📝 |
| `MODEL` | Data model | 📝 |
| `SCHEMA` | Schema definition | 🔴 |
| `CONSTANT` | Constant value | 🔴 |
| `PATH` | Path entity | ✅ |
| `FOLDER` | Folder entity | 🟡 |
| `FILE` | File entity | 🟡 |
| `LAYER` | Layer entity | ✅ |
| `PROPERTY` | Node property | 🔴 |
| `METHOD` | Node method | 🔴 |
| `MODULE` | Module structure | 🔴 |
| `CONCEPT` | Conceptual grouping | 🔴 |

### Summary
- **File-system entity types** (ContentNode, FolderNode, StartingPointNode) are **missing** from the codebase `NodeType` enum
- **Architectural taxonomy types** (CLASS, ABSTRACT_CLASS, PIPELINE, STAGE, ADAPTER, etc.) are **extra** — these describe architecture, not file system entities
- Only `PATH`, `FOLDER`, `FILE`, `LAYER` partially overlap

---

## C. Relation Type Enum Comparison

### Spec SemanticRelationType (05_semantic_relations.md)
| Relation (Spec) | Meaning | Codebase Equivalent | Match? |
|----------------|---------|-------------------|--------|
| `DEPENDS_ON` | File A depends on File B | `RelationType.DEPENDS_ON` exists | ✅ |
| `REFERENCES` | File A references File B | ❌ | ❌ |
| `IMPORTS` | Module imports | ❌ | ❌ |
| `CONTAINS_SEMANTIC` | Folder contains semantic grouping | ❌ | ❌ |
| `SIMILAR_TO` | Content/type similarity | ❌ | ❌ |
| `PRECEDES` | Execution/processing order | ❌ | ❌ |
| `GROUPED_WITH` | User-defined grouping | `RelationType.GROUPS` (different direction) | 🟡 |
| `CUSTOM` | Extensible custom relation | ❌ | ❌ |

### Codebase RelationType (taxonomy/core.py)
| Relation (Code) | Used For | In Spec? |
|----------------|---------|---------|
| `INHERITS` | Class inheritance | 🔴 |
| `COMPOSES` | Composition relationship | 🔴 |
| `DEPENDS_ON` | Dependency | ✅ |
| `IMPLEMENTS` | Implementation | 🔴 |
| `REGISTERS` | Registration pattern | 🔴 |
| `FLOWS_TO` | Data flow | 🔴 |
| `TRIGGERS` | Trigger relationship | 🔴 |
| `INVALIDATES` | Cache invalidation | 🔴 |
| `CACHES` | Caching relationship | 🔴 |
| `PERSISTS` | Persistence relationship | 🔴 |
| `SERIALIZES` | Serialization | 🔴 |
| `USES` | Usage relationship | 🔴 |
| `GROUPS` | Grouping | 🟡 |
| `OWNED_BY` | Ownership | 🔴 |
| `CONTAINS` | Containment | 🔴 |
| `CREATES` | Creation relationship | 🔴 |
| `ASSOCIATED_WITH` | Association (Path→AbsolutePath) | 🔴 |
| `HAS_PATH` | Entity→Path link | 🔴 |

### Summary
- **Semantic file-system relations** (IMPORTS, REFERENCES, SIMILAR_TO, PRECEDES, GROUPED_WITH, CONTAINS_SEMANTIC, CUSTOM) are **mostly missing**
- **Architectural relations** (INHERITS, COMPOSES, IMPLEMENTS, DEPENDS_ON, etc.) serve the taxonomy graph, not file-system semantic discovery
- `ASSOCIATED_WITH` and `HAS_PATH` exist in codebase but not in spec's SemanticRelationType

---

## D. Layer Architecture Matrix

### Spec-defined System Layers vs Codebase

| Layer (Spec) | Spec Level | Code Representation | Populated? | Queryable? |
|-------------|-----------|--------------------|-----------|-----------|
| **Persistence Layer** | System_Layers/10 | `KuzuGraphAdapter`, `GraphDBAdapter` ABC | ✅ (Kuzu tables) | ✅ (Cypher via execute) |
| **Cache/Memory Layer** | System_Layers/11 | `CacheManager`, `NodeCacheStore`, `HashCacheStore`, `EmbeddingCacheStore`, `QueryCacheStore` | ✅ | ✅ |
| **Presentation Layer** | System_Layers/14 | Not implemented | ❌ | ❌ |
| **Artifacts & Export** | System_Layers/15 | Not implemented | ❌ | ❌ |
| **Recovery/Pipeline** | cross-cutting | `Pipeline`, `Stage`, `RecoveryConfig`, `RecoveryContext` | ✅ | ✅ |

### Spec-defined File System Layers (depth-based) vs Codebase

| Layer Depth (Spec) | Spec Level | Code Representation | Populated? | Queryable? |
|-------------------|-----------|--------------------|-----------|-----------|
| Depth 0 (root) | 03_layer_entity.md | Kuzu `Layer` table | ❌ Never populated | ❌ |
| Depth 1 | 03_layer_entity.md | Kuzu `Layer` table | ❌ Never populated | ❌ |
| Depth N | 03_layer_entity.md | Kuzu `Layer` table | ❌ Never populated | ❌ |
| Layer<->Node relationship | 07_registry.md | `LAYER_HAS_PATH` rel table | ❌ Never populated | ❌ |

---

## E. Data Structure Alignment

### Key Field Comparison

| Field Name | Spec Defined On | Codebase Location | Exists? |
|-----------|----------------|-----------------|---------|
| `id` (UUID) | FileSystemNode | `TaxonomyNode.id` (STRING), Path/Folder/File.id (STRING) | ✅ |
| `name` | FileSystemNode | `TaxonomyNode.name`, Folder.name, File.name | ✅ |
| `depth` | FileSystemNode, Layer | `Path.depth`, `TaxonomyNode.depth` | ✅ |
| `parent_id` | FileSystemNode | `TaxonomyNode.parent_id` (partial — only in cache/seed) | 🟡 |
| `children_ids` | FileSystemNode | Not present. Children resolved via HAS_PATH rel | ❌ |
| `sibling_ids` | FileSystemNode | Not present | ❌ |
| `size`/`file_size` | ContentNode | `File.file_size` | ✅ |
| `extension` | ContentNode | `File.extension`, `TaxonomyNode.extension` | ✅ |
| `modified_time` | ContentNode | `File.modified_time`, `TaxonomyNode.modified_time` | ✅ |
| `created_time` | ContentNode | Not present | ❌ |
| `accessed_time` | ContentNode | Not present | ❌ |
| `content` (polymorphic) | ContentNode | Generic `text` STRING + `embedding` FLOAT[] | 🟡 |
| `path_hash` | Path (codebase innovation) | `Path.path_hash`, `Folder.path_hash`, `File.path_hash`, `TaxonomyNode.path_hash` | 🔴 |
| `absolute_path` | AbsolutePath | `Path.absolute_path` | ✅ |
| `relative_path` | RelativePath | `Path.relative_path` | ✅ |
| `platform` (OS) | AbsolutePath | Not present | ❌ |
| `is_entry_point` | StartingPointNode | `Folder.is_entry_point` | ✅ |
| `version` (int) | VersionedMixin | Not present (replaced by timestamp-based lifecycle_state) | ❌ |
| `state`/`lifecycle_state` | NodeState enum | `lifecycle_state` STRING on all Kuzu tables | 🟡 |
| `last_modified` | VersionedMixin | Not present | ❌ |
| `file_count` | Layer | Not present in Layer table | ❌ |
| `folder_count` | Layer | Not present in Layer table | ❌ |
| `total_size` | Layer | Not present in Layer table | ❌ |
| `node_ids` | Layer | Not present (LAYER_HAS_PATH rel exists but unused) | ❌ |
| `insights` | Layer | Not present | ❌ |
| `raw_data` (bytes) | ContentBase | Not present (content stored as decoded text) | ❌ |
| `content_hash` | ContentBase | `HashCacheEntry.content_hash` (cache only) | 🟡 |
| `mime_type` | ContentBase | Not present | ❌ |
| `embedding_id` | ContentBase | Not present (vectors managed via FAISS index) | ❌ |
| `source_file` | FileSystemNode (codebase) | `TaxonomyNode.source_file` | 🔴 |
| `is_dir` | (codebase innovation) | `TaxonomyNode.is_dir` | 🔴 |
| `artifact_type` | (codebase innovation) | `TaxonomyNode.artifact_type`, dynamic content tables | 🔴 |
| `parent_path` | (codebase innovation) | `TaxonomyNode.parent_path` | 🔴 |

Legend: ✅ Exists and matches spec | 🟡 Partial match | ❌ Missing | 🔴 Extra (codebase-only)

---

## F. Key Gaps — Critical for Querying

### F.1 Critical (Blocks P-21 Query Pipeline)

| # | Gap | Impact | Spec Reference | Code Reference |
|---|-----|--------|---------------|----------------|
| 1 | **Layer table never populated** | Cannot query "all files at depth N" without nested queries. `layers.depth` index missing. | 03_layer_entity.md, 07_registry.md | `path_to_taxonomy.py:388-396` table defined but never written; `LAYER_HAS_PATH` rel never created |
| 2 | **No parent-child relationships** | Cannot traverse folder hierarchy in-graph. `parent_id`, `children_ids`, `sibling_ids` not stored. Hierarchical queries (`all descendants of folder X`) require external path prefix matching. | 04_node_types.md (FileSystemNode) | `path_to_taxonomy.py` — only FOLDER_HAS_PATH/FILE_HAS_PATH edges to Path |
| 3 | **No Semantic Relations in Kuzu** | Cannot query cross-file relations (imports, depends_on, references, similar_to, etc.). The `RelationType` enum's semantic values (REFERENCES, IMPORTS, SIMILAR_TO, etc.) have no Kuzu rel tables. | 05_semantic_relations.md | `taxonomy/core.py` RelationType — only architectural relations have rel tables |
| 4 | **No Context system** | Cannot group or filter queries by semantic context. `ContextRegistry`, `ContextScope` not implemented. | 08_context_system.md | Missing entirely |
| 5 | **Layer entity schema mismatch** | Even if populated, Layer table columns don't match spec (missing `file_count`, `folder_count`, `total_size`, `node_ids`, `insights`). Has `path_hash`, `level`, `label` instead. | 03_layer_entity.md | `path_to_taxonomy.py:388-396` |

### F.2 Important (Limits Query Expressiveness)

| # | Gap | Impact | Spec Reference | Code Reference |
|---|-----|--------|---------------|----------------|
| 6 | **No depth-based aggregation** | No pre-computed layer stats (file count per layer, size per layer). Must aggregate at query time. | 03_layer_entity.md `compute_stats()` | Missing |
| 7 | **No created_time / accessed_time** | Cannot query "files created in date range". `ContentNode` spec defines both. | 04_node_types.md | `File` table lacks both columns |
| 8 | **No OSPlatform tracking** | Cross-platform path operations (`cross_platform_path()`) not supported. `AbsolutePath.platform` missing. | 20_path_entity.md | `Path` table no platform column |
| 9 | **No version tracking** | Cannot detect mutation order. `VersionedMixin.version` (int) not stored. Only `lifecycle_state` string available. | 02_data_structures_enums.md, 07_registry.md `mark_deleted`/`mark_renamed` | All Kuzu tables lack version column |
| 10 | **Content subtypes collapsed** | Cannot query by content type (code vs text vs markup). All content stored as generic `text` + `artifact_type`. `CodeContent.language`, `TextContent.line_count`, etc. missing. | 06_content_component.md | `graph_storage.py` — generic schema |
| 11 | **Dual-write TaxonomyNode table** | Architecture taxonomy nodes and path-legacy nodes share same table. `node_type='path'` legacy nodes mixed with architecture Layer/Class nodes. Query ambiguity. | N/A (codebase design) | `path_to_taxonomy.py:314-360` dual-writes to TaxonomyNode |

### F.3 Minor (Partial or Workaround Exists)

| # | Gap | Workaround | Spec Reference |
|---|------|-----------|---------------|
| 12 | StartingPoint not a distinct node | Use `is_entry_point=true` filter on Folder | 04_node_types.md |
| 13 | No Embedding Kuzu table | FAISS index for vector search; no metadata table | 09_embeddings.md |
| 14 | No FileSystemRegistry class | Uses Kuzu queries + CacheManager stores instead | 07_registry.md |
| 15 | Missing `content` (lazy-loaded) field | Content stored in dynamic tables; loaded via `source_path` join | 04_node_types.md, 06_content_component.md |

---

## G. Compatibility Assessment

### Entity Compatibility

| Entity | Compatibility | Notes |
|--------|-------------|-------|
| Layer | ❌ Missing | Table exists but never populated |
| FileSystemNode | 🟡 Partial | Parent/children/sibling relationships missing |
| ContentNode | 🟡 Partial | Missing created_time, accessed_time; no content column |
| FolderNode | 🟡 Partial | file_children/folder_children missing; structure via HAS_PATH |
| StartingPointNode | 🟡 Partial | is_entry_point boolean; no dedicated entity |
| AbsolutePath | ✅ Fully Compatible | Path table with absolute_path, path_hash, depth |
| RelativePath | 🟡 Partial | relative_path string only, not separate entity |
| ContentBase | 🟡 Partial | Generic text+embedding; no polymorphic subclasses |
| TextContent | ❌ Missing | No Pydantic class; unified into generic content |
| CodeContent | ❌ Missing | No Pydantic class; parser output artifacts only |
| MarkupContent | ❌ Missing | No Pydantic class |
| DataContent | ❌ Missing | No Pydantic class |
| BinaryContent | ❌ Missing | No Pydantic class |
| ImageContent | ❌ Missing | No Pydantic class |
| ContentFactory | ❌ Missing | Not implemented |
| SemanticRelation | ❌ Missing | Not in Kuzu; no rel tables for file-system relations |
| NodeSemanticRegistry | ❌ Missing | Not implemented |
| SemanticRelationRegistry | ❌ Missing | Not implemented |
| Context | ❌ Missing | Not implemented |
| ContextRegistry | ❌ Missing | Not implemented |
| Embedding | 🟡 Partial | In-memory cache + FAISS; no Kuzu table |
| EmbeddingRegistry | 🟡 Partial | Replaced by FAISS index + cache stores |
| FileSystemRegistry | 🟡 Partial | Replaced by Kuzu + CacheManager pattern |
| VersionedMixin | 🟡 Partial | lifecycle_state only; no version counter or last_modified |
| NodeState | 🟡 Partial | LifecycleNodeState similar but different members |
| OSPlatform | ❌ Missing | Not used in codebase |
| SemanticRelationType | ❌ Missing | Codebase uses different RelationType enum |
| ContextScope | ❌ Missing | Not implemented |

### Schema Compatibility

| Schema Element | Compatibility | Notes |
|---------------|-------------|-------|
| TAXONOMY_NODE_SCHEMA (codebase) | 🔴 Extra | Not in spec; shared by taxonomy graph and path legacy nodes |
| Kuzu Path table | 🔴 Extra | Not in spec (AbsolutePath/RelativePath are Pydantic in spec) |
| Kuzu Folder table | 🟡 Partial | Subset of FolderNode spec |
| Kuzu File table | 🟡 Partial | Subset of ContentNode spec |
| Kuzu Layer table | 🟡 Partial | Schema diverges from spec (different columns) |
| dynamic content tables | 🔴 Extra | Not in spec; replaces ContentBase subclasses |
| HAS_PATH rel tables | 🔴 Extra | Not in spec; codebase innovation |
| lifecycle_state STRING | 🟡 Partial | Replaces VersionedMixin.state |
| path_hash STRING | 🔴 Extra | Codebase key; not in spec |

---

## H. Recommendations for Query Layer (P-21)

### H.1 What Must Be Fixed Before Building P-21

1. **🟡 CRITICAL: Populate Layer table** — The `Layer` Kuzu table must be populated with per-depth aggregates (file_count, folder_count, total_size). Add a `ComputeLayerStats` stage in the path pipeline after `path_to_taxonomy`. Without this, depth-based queries require expensive aggregations.

2. **🟡 CRITICAL: Add parent-child hierarchy** — Store `parent_id` relationship between Path/Folder/File nodes. Without this, "find all descendants" queries are impossible in-graph (require external string prefix matching on absolute_path).

3. **🟡 HIGH: Implement file-system Semantic Relation tables** — Create Kuzu rel tables for `IMPORTS`, `REFERENCES`, `DEPENDS_ON`, `SIMILAR_TO`, `CONTAINS_SEMANTIC`, `PRECEDES`, `GROUPED_WITH`. These are distinct from the architectural taxonomy relations (`INHERITS`, `COMPOSES`, etc.). The query pipeline depends on these for cross-file semantic queries.

4. **🟡 HIGH: Align Layer schema with spec** — Add `file_count`, `folder_count`, `total_size`, `node_ids`, `insights` columns to the Layer table, or create a migration. Current schema (`id, name, path_hash, level, label, lifecycle_state`) does not match spec requirements.

5. **🟡 HIGH: Isolate path-legacy TaxonomyNode nodes** — Separate architectural taxonomy nodes from path-legacy nodes. Either: (a) use a different table for path-legacy nodes, or (b) add a discriminant column. Current dual-write creates ambiguity for queries.

### H.2 Entities Ready for Querying NOW

| Entity | Ready? | Query Pattern | Example |
|--------|--------|--------------|---------|
| **Path** | ✅ | Path lookup, path_hash matching, depth filter | `MATCH (p:Path) WHERE p.depth = 1 RETURN *` |
| **File** | ✅ | File metadata, extension filter, lifecycle filter | `MATCH (f:File {extension: ".py"}) RETURN *` |
| **Folder** | ✅ | Entry point detection, lifecycle filter | `MATCH (f:Folder {is_entry_point: true}) RETURN *` |
| **TaxonomyNode** (arch) | ✅ | Architecture queries, status/domain/type filters | `MATCH (t:TaxonomyNode {domain: "entity"}) RETURN *` |
| **HAS_PATH rel** | ✅ | File→Path / Folder→Path traversal | `MATCH (f:File)-[:FILE_HAS_PATH]->(p:Path) RETURN *` |
| **Content tables** | ✅ | Full-text/content search by source_path | `MATCH (n:readme) WHERE n.source_path = $sp RETURN *` |
| **Type enum tables** | ✅ | NodeType/DomainType/Status lookups | `MATCH (t:TaxonomyNode)-[:has_node_type]->(nt:NodeType) RETURN *` |

### H.3 Query Patterns Made Possible by Current Implementation

1. **Path-based file lookup**: `MATCH (f:File)-[:FILE_HAS_PATH]->(p:Path) WHERE p.path_str = $path RETURN f.*`
2. **Depth-based filtering**: `MATCH (p:Path) WHERE p.depth = $d RETURN p.*`
3. **Extension-based filtering**: `MATCH (f:File {extension: ".py"}) RETURN f.*`
4. **Lifecycle state filtering**: `MATCH (n) WHERE n.lifecycle_state = 'deleted' RETURN n.*`
5. **Architecture taxonomy queries**: `MATCH (t:TaxonomyNode {domain: "entity"}) RETURN t.*`
6. **Content cross-reference**: `BiDirectionalQuery.content_for_taxonomy(id)` / `taxonomy_for_content(id, table)`
7. **Full path context**: `BiDirectionalQuery.full_path_context(path)` — returns Path, File/Folder, Content, Taxonomy for a path
8. **Cache-powered queries**: Query cache with model-aware isolation, node cache by path/type
9. **Enum-based classification queries**: `MATCH (t:TaxonomyNode)-[:has_domain]->(d:DomainType {name: "entity"}) RETURN t.*`
10. **Content cascade queries**: File deletion cascades to content nodes and vector index removal

### H.4 Query Patterns Blocked by Gaps

| Blocked Pattern | Blocked By | Severity |
|----------------|-----------|---------|
| "Find all files in depth 2" (via Layer) | Layer table never populated | 🔴 |
| "Find all descendants of folder X" | No parent_id/children_ids hierarchy | 🔴 |
| "Find files that import module X" | No SemanticRelation (IMPORTS) table | 🔴 |
| "Find files similar to file Y" | No SemanticRelation (SIMILAR_TO) or Embedding Kuzu table | 🔴 |
| "Find files in context 'backend'" | Context system not implemented | 🔴 |
| "Find files created between dates" | No created_time on File table | 🟡 |
| "Find files by content type (code vs markup)" | Polymorphic content subclasses not stored | 🟡 |
| "Find files by programming language" | No language field on File/content tables | 🟡 |
| "Find recently modified files (by version)" | No version counter | 🟡 |
| "Find files across OS platforms" | No OSPlatform tracking | 🟡 |
| "Layer N statistics summary" | Layer table not populated, no compute_stats | 🟡 |
| "Walk parent chain to root" | No parent_id relationship chain | 🔴 |
| "Find siblings of file X" | No sibling_ids | 🔴 |
| "Semantic graph path between two files" | No SemanticRelationRegistry.find_path() | 🔴 |
| "Get all embeddings for file X" | No Embedding Kuzu table; only FAISS by content_hash | 🟡 |

---

## Appendix: Files Read

### Spec Documents (10 files)
1. `docs/00_index.md` — Full doc structure index
2. `docs/architecture.md` — Architecture specification index
3. `docs/System_Entities/01_overview.md` — Overview and Core Concepts
4. `docs/System_Entities/02_data_structures_enums.md` — Enums & VersionedMixin
5. `docs/System_Entities/03_layer_entity.md` — Layer Entity
6. `docs/System_Entities/04_node_types.md` — Node Types (FileSystemNode, ContentNode, FolderNode, StartingPointNode)
7. `docs/System_Entities/05_semantic_relations.md` — Semantic Relations System
8. `docs/System_Entities/06_content_component.md` — Content Component (Polymorphic)
9. `docs/System_Entities/07_registry.md` — FileSystemRegistry
10. `docs/System_Entities/08_context_system.md` — Context System
11. `docs/System_Entities/09_embeddings.md` — Embeddings Model
12. `docs/System_Entities/20_path_entity.md` — Path Entity

### System Layers Docs (4 files)
13. `docs/System_Layers/10_persistence_layer.md` — Persistence Layer
14. `docs/System_Layers/11_cache_layer.md` — Cache/Memory Layer
15. `docs/System_Layers/14_presentation_layer.md` — Presentation Domain
16. `docs/System_Layers/15_artifacts_export.md` — Artifacts & Export Schemas

### System Domain By Layer / Supporting (1 file noted; 7 in directory)
17. `docs/System_Domain_By_Layer/` — directory browsed (7 files: path_handling, insights, configuration, module_structure, state_machine, architecture_decisions, abstract_template_pattern)

### Codebase Files (17 files)
18. `taxonomy/core.py` — TaxonomyNode, enums, TaxonomyGraph, TaxonomySubGraph
19. `taxonomy/main.py` — Kuzu table creation, taxonomy node/edge definition
20. `adapters/stages/path_to_taxonomy.py` — Path/Folder/File/Layer table creation and population
21. `adapters/stages/taxonomy_graph_storage.py` — Taxonomy schema, enum populating, node/edge insertion
22. `adapters/stages/graph_storage.py` — Dynamic content table creation
23. `adapters/stages/taxonomy_diff.py` — Lifecycle state machine (diff in-memory vs stored)
24. `adapters/interfaces.py` — ABC interfaces (EmbeddingAdapter, GraphDBAdapter, VectorIndexAdapter)
25. `adapters/pipeline.py` — Pipeline/Stage/ProcessingUnit ABCs with recovery
26. `adapters/cache/_stages/cache_filter.py` — Cache filtering logic (classify paths new/active/deleted)
27. `adapters/cache/_stores/node_store.py` — Node cache store (seed_from_kuzu, get_all_paths)
28. `adapters/cache/_manager.py` — CacheManager orchestrator
29. `adapters/cache/_models.py` — Cache entry models (NodeCacheEntry, HashCacheEntry, etc.)
30. `adapters/payload_schemas.py` — Payload schemas (TypedDicts)
31. `adapters/graph.py` — KuzuGraphAdapter implementation
32. `adapters/queries/bidirectional.py` — BiDirectionalQuery (taxonomy<->content bridge)
33. `adapters/recovery.py` — RecoveryPolicy (RetryConfig, StageRecoveryConfig, RecoveryAction)
34. `test_p22_integration.py` — P-22 integration test (1667 lines, 15 scenarios)

---

*End of report. Generated from 34 source files (12 spec + 1 directory browse + 17 codebase + 4 system layers).*
