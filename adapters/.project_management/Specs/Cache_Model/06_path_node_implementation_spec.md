# Path as NodeType — Implementation Spec

> **Note:** The changes described here were implemented simultaneously with the `FileNode→ContentNode` rename. The taxonomy restructure is now **complete** (C-06).

## 1. Existing Node Landscape

### NodeType Enum (taxonomy/core.py:34-53)

| Member | Value | Count | Example Nodes |
|--------|-------|-------|--------------|
| CLASS | "class" | ~30 | FileSystemNode, ContentNode, FolderNode, Path*, Layer, SemanticRelation, Context, Embedding |
| ABSTRACT_CLASS | "abstract_class" | ~6 | ContentBase, PersistenceAdapter, CacheAdapter, Stage, Pipeline |
| ENUM | "enum" | ~13 | NodeState, OSPlatform, FileType, ExportFormat |
| MIXIN | "mixin" | 2 | Mixins, VersionedMixin |
| REGISTRY | "registry" | ~8 | FileSystemRegistry, ContextRegistry, EmbeddingRegistry |
| COMPONENT | "component" | 0 | (unused) |
| FACTORY | "factory" | 1 | ContentFactory |
| PIPELINE | "pipeline" | ~8 | ScanPipeline, DiffPipeline, QueryPipeline |
| STAGE | "stage" | 0 | (unused — STAGE_CONTRACT used instead) |
| STAGE_CONTRACT | "stage_contract" | ~70 | ValidateStartingPoint, TraverseDirectory |
| ADAPTER | "adapter" | ~7 | GraphDBAdapter, EmbeddingCacheAdapter |
| CONFIG | "config" | 4 | PersistenceConfig, CacheConfig, EmbeddingConfig, ScanConfig |
| MODEL | "model" | 2 | StageContext, StageResult |
| SCHEMA | "schema" | 0 | (unused) |
| CONSTANT | "constant" | 0 | (unused) |
| PROPERTY | "property" | 0 | (unused) |
| METHOD | "method" | 0 | (unused) |
| MODULE | "module" | 0 | (unused) |
| CONCEPT | "concept" | ~15 | Enums, Entities, ContentSystem, PathHandling |
| **PATH** | **"path"** | **0** | **(proposed)** |

*Path is currently NodeType.CLASS — needs migration.

### Path-Related Nodes (all in taxonomy/main.py)

| Name | Line | Current NodeType | Domain | Key Properties |
|------|------|-----------------|--------|---------------|
| `Path` | 216 | ~~`CLASS`~~ → `PATH` | ENTITY | folders, associated_file_id → (reversed), layer_depth |
| `FileSystemNode` | 103 | `CLASS` | ENTITY | ~~absolute_path~~ (removed — now ASSOCIATED_WITH→AbsolutePath), depth, parent_id |
| `ContentNode` | 115 | `CLASS` | ENTITY | size, extension, modified_time (formerly `FileNode` — renamed) |
| `FolderNode` | 126 | `CLASS` | ENTITY | file_children, folder_children |
| `StartingPointNode` | 138 | `CLASS` | ENTITY | depth=0(frozen), original_name |
| `PathHandling` | 488 | `CONCEPT` | CROSS_DOMAIN | — |
| `FileSystemRegistry` | 335 | `REGISTRY` | ENTITY | nodes, layers, starting_point |

**Simultaneous changes applied:**
- `FileNode` → `ContentNode` rename (the node carries content, not just a "file")
- Old `Path` entity (Python CLASS) removed — replaced by `Path`/`AbsolutePath`/`RelativePath` taxonomy nodes at `NodeType.PATH`
- `FileSystemNode.absolute_path` property removed → replaced by `ASSOCIATED_WITH` → `AbsolutePath` relationship
- `Path.associated_file_id` direction reversed → `ContentNode.ASSOCIATED_WITH` → `AbsolutePath`

### Key Existing Edges

```
Path --[INHERITS]--> VersionedMixin                    (main.py:226)
FileSystemRegistry --[DEPENDS_ON]--> Path               (main.py:684)
FileSystemNode --[INHERITS]--> VersionedMixin           (main.py:113)
ContentNode --[INHERITS]--> FileSystemNode              (main.py:124)  (renamed from FileNode)
FolderNode --[INHERITS]--> FileSystemNode               (main.py:136)
StartingPointNode --[INHERITS]--> FolderNode            (main.py:148)
ContentNode --[ASSOCIATED_WITH]--> AbsolutePath         (new — replaces associated_file_id)
```

### No TaxonomyNode Python Subclasses Exist

Every node in the entire taxonomy (82+ nodes across main.py and subgraphs) is instantiated as a plain `TaxonomyNode(...)` with `node_type=NodeType.XXX`. There are zero `class X(TaxonomyNode)` definitions. The discriminator is purely the `node_type` enum field on the dataclass. `TaxonomyNode` has no `__init_subclass__` mechanism.

---

## 2. Proposed Changes

### 2.1 Add `NodeType.PATH` to Enum

**File:** `taxonomy/core.py:34` (inside `class NodeType(str, Enum)`)

Insert `PATH` before `PIPELINE` (alphabetical order):

```python
class NodeType(str, Enum):
    ...
    PATH = "path"
    PIPELINE = "pipeline"
    ...
```

There is no `__init_subclass__` or metaclass registration that needs updating.

### 2.2 Path Nodes (Flat Pattern — following existing convention)

Since no Python subclasses of `TaxonomyNode` exist in the codebase, all Path nodes should follow the same flat pattern to maintain consistency. If Python subclasses are desired later, they can be introduced independently without breaking the storage layer.

**File:** `taxonomy/main.py`

#### a) Change existing `Path` node from CLASS to PATH

```python
# Before (line 218):
node_type=NodeType.CLASS,

# After:
node_type=NodeType.PATH,
```

Additionally, expand its properties to match cache-model requirements:

```python
path_entity = g.add_node(TaxonomyNode(
    name="Path",
    node_type=NodeType.PATH,
    domain=DomainType.ENTITY,
    source_file="System_Entities/20_path_entity.md",
    parent_id=entities_domain.id,
    status=Status.DOCUMENTED,
    properties=[
        "folders", "associated_file_id", "layer_depth",
        "absolute_path",        # Normalized OS path
        "relative_path",        # Relative from starting point
        "path_hash",            # SHA256 of absolute_path
        "is_directory",         # Bool flag
        "last_observed",        # Unix timestamp
    ],
    methods=[
        "to_relative_string", "append_folder", "set_file", "clear_file",
        "to_absolute", "to_platform_path", "normalize",
    ],
))
```

#### b) Add `AbsolutePath` node

```python
absolute_path_entity = g.add_node(TaxonomyNode(
    name="AbsolutePath",
    node_type=NodeType.PATH,
    domain=DomainType.ENTITY,
    source_file="System_Entities/20_path_entity.md",
    parent_id=entities_domain.id,
    status=Status.PLANNED,
    properties=[
        "absolute_path", "path_hash",
        "filesystem_root",          # "/" or "C:\"
        "drive_letter",             # Windows: "C:", POSIX: None
        "segments",                 # Split path components
        "exists",                   # Whether path exists on disk
    ],
    methods=[
        "to_relative", "resolve_symlinks",
        "get_parent", "join", "exists_on_disk",
    ],
))
g.add_relation(absolute_path_entity.id, path_entity.id, RelationType.INHERITS)
```

#### c) Add `RelativePath` node

```python
relative_path_entity = g.add_node(TaxonomyNode(
    name="RelativePath",
    node_type=NodeType.PATH,
    domain=DomainType.ENTITY,
    source_file="System_Entities/20_path_entity.md",
    parent_id=entities_domain.id,
    status=Status.PLANNED,
    properties=[
        "relative_path", "base_path",    # What it's relative to
        "segments", "depth",
        "traversal",                     # Up-levels (..) count
    ],
    methods=[
        "to_absolute", "resolve_from_base", "normalize_dot_segments",
    ],
))
g.add_relation(relative_path_entity.id, path_entity.id, RelationType.INHERITS)
```

### 2.3 Optional Intermediate `PathNode` Base Class (Deferred)

If Python subclasses are desired in a future phase, they would look like:

```python
class PathNode(TaxonomyNode):
    node_type: NodeType = NodeType.PATH

class AbsolutePath(PathNode):
    pass  # inherits node_type=NodeType.PATH

class RelativePath(PathNode):
    pass
```

However, this **requires** adding `__init_subclass__` to `TaxonomyNode` to auto-set `node_type`, or all subclasses must explicitly set it. Since the current codebase has no subclass pattern, this would be a novel addition. **Recommendation: defer to Phase 2.**

### 2.4 New and Updated Relationships

```python
# Path hierarchy
g.add_relation(absolute_path_entity.id, path_entity.id, RelationType.INHERITS)
g.add_relation(relative_path_entity.id, path_entity.id, RelationType.INHERITS)

# Existing Path inherits VersionedMixin (already present at line 226)
g.add_relation(path_entity.id, versioned_mixin.id, RelationType.INHERITS)

# FileSystemNode to Path bridge (replaces string property)
g.add_relation(fs_node.id, path_entity.id, RelationType.ASSOCIATED_WITH)

# Registry depends on Path (already present at line 684)
g.add_relation(fs_registry.id, path_entity.id, RelationType.DEPENDS_ON)
```

**New RelationType:** Add `ASSOCIATED_WITH` to the enum in `core.py:56`:

```python
class RelationType(str, Enum):
    ...
    ASSOCIATED_WITH = "associated_with"
    ...
```

This allows FileSystemNode (and its subclasses ContentNode, FolderNode) to link to their corresponding Path node via a graph edge instead of an embedded string property.

---

## 3. Impact Analysis Per File

### 3.1 `taxonomy/core.py`

| Change | Lines | Risk |
|--------|-------|------|
| Add `PATH = "path"` to `NodeType` | +1 | None |
| Add `ASSOCIATED_WITH = "associated_with"` to `RelationType` | +1 | None |
| (Optional) Add `__init_subclass__` for auto node_type | ~5 | Low — new pattern |

### 3.2 `taxonomy/main.py`

| Change | Lines | Risk |
|--------|-------|------|
| Change `Path` node_type: `CLASS` → `PATH` | 1 | Low |
| Expand `Path` properties list | diff ~5 | None |
| Add `AbsolutePath` node + edges | ~25 | Low |
| Add `RelativePath` node + edges | ~25 | Low |
| Add `ASSOCIATED_WITH` edge from FileSystemNode to Path | 1 | Low |
| Rename `FileNode` → `ContentNode` | 1 | Low |
| Remove `FileSystemNode.absolute_path` property | 1 | Low |
| Reverse `Path.associated_file_id` → `ContentNode.ASSOCIATED_WITH` → `AbsolutePath` | 2 | Low |

### 3.3 `adapters/stages/taxonomy_graph_storage.py`

**No changes required.** Here is why:

- **`_EnumPopulateUnit`** (line 53-72): Extracts distinct `node_type` values dynamically:
  ```python
  "NodeType": sorted({n.node_type.value for n in taxonomy.nodes.values()}),
  ```
  Adding `NodeType.PATH` and using it in nodes automatically populates the Kuzu `NodeType` table. No hardcoded enum list.

- **`_TaxonomyNodeInsertUnit`** (line 75-137): Treats all `TaxonomyNode` instances uniformly. No type-specific branching. Path nodes use the same `TaxonomyNode` table with the same fields (`id, uuid, name, description, source_file, embedding, lifecycle_state`).

- **`_ClassifyUnit`** (line 140-200): Uses `node.node_type.value` generically. New enum values work without changes.

- **DDL** (line 33-48): Creates a single generic `TaxonomyNode` table. No per-type columns. Adding path-related relationship tables is automatic: `for rt in RelationType:` iterates all enum members including new `ASSOCIATED_WITH`.

- **`_TaxonomyEdgeUnit`** (line 203-248): Uses `edge.relation.value` — same dynamic handling.

### 3.4 `adapters/stages/taxonomy_load.py`

**No changes required.** The `TaxonomyLoader` already supports optional `node_types` filtering (line 12, 46-47). If selective path loading is desired:

```python
loader = TaxonomyLoader(build_fn=build_main_taxonomy, node_types=frozenset({"path"}))
```

This already works without code changes.

### 3.5 `adapters/stages/taxonomy_diff.py`

**No code changes needed**, but the diff unit has a **blind spot** critical for migration:

`_TaxonomyDiffUnit` (line 28-101) compares nodes by `name`, `description`, and `source_file` only:
```python
if (stored["name"] != node.name or
        stored.get("description") != (node.description or "")):
    node_states[node.id] = LifecycleNodeState.UPDATED
```

It does **NOT** compare `node_type` or `domain`. This means:
- When `Path` changes from `NodeType.CLASS` to `NodeType.PATH`, the diff stage marks it `ACTIVE` (unchanged)
- `_ClassifyUnit` only re-creates classification edges for `CREATED` or `UPDATED` nodes, not `ACTIVE` ones
- Result: the old `CLASS` classification remains in Kuzu even though the in-memory node now says `PATH`

**Recommendation for incremental mode migration:** either:
1. Add `node_type` and `domain` comparison to `_TaxonomyDiffUnit` (permanent fix)
2. Or document that the first run with `NodeType.PATH` must use `mode="recreate"` (simpler)

### 3.6 Cache Stores (not yet implemented — specs 01, 02, 03)

**Planned** `node_store.py` (NodeCacheStore) needs path-aware seeding:

```python
def seed_from_kuzu(self, graph: GraphDBAdapter) -> int:
    rows = graph.execute(
        "MATCH (n:TaxonomyNode)-[:has_node_type]->(t:NodeType) "
        "RETURN n.id, n.uuid, n.name, n.description, t.name AS node_type"
    )
    for row in rows:
        entry = NodeCacheEntry(...)
        self._by_uuid[row["uuid"]] = entry
        # Secondary index for PATH nodes only
        if row["node_type"] == "path":
            self._by_path[row["name"]] = row["uuid"]  # or absolute_path from properties
```

The `by_path` index should only index nodes with `node_type=NodeType.PATH` (or its sub-nodes). Non-path nodes do not participate in path-string lookups.

---

## 4. Kuzu Schema

### Current DDL (taxonomy_graph_storage.py:33-48)

```sql
CREATE NODE TABLE TaxonomyNode (
    id            STRING,
    uuid          STRING,
    name          STRING,
    description   STRING,
    source_file   STRING,
    embedding     FLOAT[384],
    lifecycle_state STRING,
    PRIMARY KEY (id)
)

CREATE NODE TABLE NodeType (id INT64, name STRING, PRIMARY KEY (id))
CREATE REL TABLE has_node_type (FROM TaxonomyNode TO NodeType)
```

### No DDL Changes Needed

Path nodes use the exact same `TaxonomyNode` table. The only change is a new row in the `NodeType` table (`"path"`) and new rows in `has_node_type` relationships.

If `ASSOCIATED_WITH` is added, Kuzu auto-creates the rel table:
```sql
CREATE REL TABLE associated_with (FROM TaxonomyNode TO TaxonomyNode, label STRING, lifecycle_state STRING)
```
This happens automatically via the `for rt in RelationType:` loop at line 47.

### Path-Specific Kuzu Queries

Query all Path nodes:
```cypher
MATCH (n:TaxonomyNode)-[:has_node_type]->(:NodeType {name: "path"})
RETURN n.id, n.name, n.description
```

Query Path node by absolute path (requires name or dedicated property):
```cypher
MATCH (n:TaxonomyNode)-[:has_node_type]->(:NodeType {name: "path"})
WHERE n.name = $absolute_path
RETURN n.id, n.uuid
```

Find FileSystemNode by associated Path:
```cypher
MATCH (f:TaxonomyNode)-[:associated_with]->(p:TaxonomyNode)
WHERE p.name = $absolute_path AND f.name CONTAINS "FileSystemNode"
RETURN f.id, f.name
```

---

## 5. Migration

### Mode: `recreate` (recommended for first run)

No migration issues. `_TaxonomySchemaUnit` drops all tables and recreates them. The `_EnumPopulateUnit` scans in-memory nodes and populates `NodeType` with `"path"`. Clean slate.

### Mode: `incremental` (risky for first run)

**Risk:** `_TaxonomyDiffUnit` does not detect `node_type` changes. If `Path` node existed in Kuzu as `NodeType.CLASS` and is now `NodeType.PATH` in memory:

1. Diff sees same `name`, `description`, `source_file` → marks `ACTIVE`
2. `_ClassifyUnit` skips `ACTIVE` nodes → no `has_node_type` edge update
3. `Path` remains classified as `CLASS` in Kuzu

**Mitigation:** Either (a) add `node_type` to the diff comparison, or (b) run first migration in `recreate` mode.

### Existing Data Impact

- `FileSystemNode.absolute_path` — **removed**. Replaced by a graph edge (`FileSystemNode --[ASSOCIATED_WITH]--> AbsolutePath`). The `properties` list on the TaxonomyNode object is documentation, not a schema constraint.
- `Path.associated_file_id` — **reversed**. Now modeled as `ContentNode --[ASSOCIATED_WITH]--> AbsolutePath`. ContentNode links TO the path, not vice-versa.
- `FileNode` — **renamed** to `ContentNode`. The name better reflects its purpose: carrying file *content* (text, metadata), not just being a "file".
- No existing Kuzu data rows need updating (in `recreate` mode, they are dropped and recreated).

---

## 6. Testing

| Scenario | What to Verify |
|----------|---------------|
| NodeType.PATH in enum | `NodeType.PATH.value == "path"` |
| Path nodes in taxonomy | `taxonomy.nodes_by_type(NodeType.PATH)` returns 3 nodes (Path, AbsolutePath, RelativePath) |
| Enum population | Kuzu `NodeType` table has row `{id: N, name: "path"}` |
| Classification | Kuzu `has_node_type` rel exists for each Path node |
| Inheritance edges | `Path --[INHERITS]--> VersionedMixin` in Kuzu |
| ASSOCIATED_WITH edge | `ContentNode --[ASSOCIATED_WITH]--> AbsolutePath` in Kuzu |
| Cache seeding | `NodeCacheStore.seed_from_kuzu()` indexes path nodes in `by_path` |
| by_path index | Only `NodeType.PATH` nodes appear in the by_path dict |
| Filtered loading | `TaxonomyLoader(node_types=frozenset({"path"}))` returns only Path nodes |
| Incremental migration | (if attempted) verify node_type change is detected by diff |
| Recreate migration | Clean Kuzu with all 3 Path nodes and correct relationships |
| rollback | `NodeType.CLASS` still works for non-path CLASS nodes |

---

## Summary of All Changes

| File | Change | Lines | Risk |
|------|--------|-------|------|
| `taxonomy/core.py` | Add `PATH = "path"` to NodeType | +1 | None |
| `taxonomy/core.py` | Add `ASSOCIATED_WITH = "associated_with"` to RelationType | +1 | None |
| `taxonomy/main.py` | Change Path node_type CLASS→PATH | 1 | Low |
| `taxonomy/main.py` | Expand Path properties | ~5 | None |
| `taxonomy/main.py` | Add AbsolutePath node + edges | ~25 | Low |
| `taxonomy/main.py` | Add RelativePath node + edges | ~25 | Low |
| `taxonomy/main.py` | Add ASSOCIATED_WITH edge (FileSystemNode→Path) | 1 | Low |
| `taxonomy/main.py` | Rename `FileNode` → `ContentNode` | 1 | Low |
| `taxonomy/main.py` | Remove `FileSystemNode.absolute_path` property | 1 | Low |
| `taxonomy/main.py` | Reverse `Path.associated_file_id` → `ContentNode→AbsolutePath` | 2 | Low |
| `taxonomy_graph_storage.py` | **None needed** | 0 | — |
| `taxonomy_diff.py` | (Optional) Add node_type diff comparison | ~5 | Low |
| `taxonomy_load.py` | **None needed** | 0 | — |

### Key Risk

Adding `NodeType.PATH` does **not** break existing taxonomy ingestion. The storage layer is fully dynamic (enum population, classification, edge creation). The only risk is in **incremental mode migration**, where the diff stage fails to detect `node_type` changes. This is managed by using `recreate` mode for the first migration.
