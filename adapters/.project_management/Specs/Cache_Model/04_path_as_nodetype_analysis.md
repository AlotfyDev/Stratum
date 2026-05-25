# Path as a NodeType — Analysis and Proposal

> **Post-hoc note:** The taxonomy restructure described below (C-06) has been **completed**. The simultaneous `FileNode→ContentNode` rename, `AbsolutePath`/`RelativePath` node addition, `FileSystemNode.absolute_path` removal, and relationship reversals are all in effect.

## Current Status

### Does `Path` exist in the Taxonomy?

**Yes, as a node** — but **not as a `NodeType` enum value**.

In `taxonomy/main.py:216-226`, a `Path` node is defined:

```python
path_entity = g.add_node(TaxonomyNode(
    name="Path",
    node_type=NodeType.CLASS,      # <-- classified as CLASS, not its own type
    domain=DomainType.ENTITY,
    source_file="System_Entities/20_path_entity.md",
    parent_id=entities_domain.id,
    status=Status.DOCUMENTED,
    properties=["folders", "associated_file_id", "layer_depth"],
    methods=["to_relative_string", "append_folder", "set_file", "clear_file"],
))
g.add_relation(path_entity.id, versioned_mixin.id, RelationType.INHERITS)
```

It also has a dependency edge to `FileSystemRegistry`:
```python
g.add_relation(fs_registry.id, path_entity.id, RelationType.DEPENDS_ON)
```

### Current `NodeType` Enum

From `taxonomy/core.py:34-53`:

```python
class NodeType(str, Enum):
    CLASS = "class"
    ABSTRACT_CLASS = "abstract_class"
    ENUM = "enum"
    MIXIN = "mixin"
    REGISTRY = "registry"
    COMPONENT = "component"
    FACTORY = "factory"
    PIPELINE = "pipeline"
    STAGE = "stage"
    STAGE_CONTRACT = "stage_contract"
    ADAPTER = "adapter"
    CONFIG = "config"
    MODEL = "model"
    SCHEMA = "schema"
    CONSTANT = "constant"
    PROPERTY = "property"
    METHOD = "method"
    MODULE = "module"
    CONCEPT = "concept"
```

There is **no `PATH` member**. Path is currently a `NodeType.CLASS`.

### Other Path-Related Entities

| Node Name | NodeType | Domain | File |
|-----------|----------|--------|------|
| `Path` | CLASS | ENTITY | `20_path_entity.md` |
| `FileSystemNode` | CLASS | ENTITY | `04_node_types.md` |
| `ContentNode` | CLASS | ENTITY | `04_node_types.md` |
| `FolderNode` | CLASS | ENTITY | `04_node_types.md` |
| `StartingPointNode` | CLASS | ENTITY | `04_node_types.md` |
| `PathHandling` | CONCEPT | CROSS_DOMAIN | `12_path_handling.md` |
| `ScanConfig` | CONFIG | CROSS_DOMAIN | `16_configuration.md` |

There is **no** `AbsolutePath` or `RelativePath` node in the taxonomy.

---

## Analysis: Should `Path` Be a Distinct `NodeType`?

### Arguments For: YES

**1. Path has distinct architecture semantics**

`Path` represents a filesystem position — a sequence of folder components plus an optional file leaf. This is semantically different from:
- `CLASS` — a general OOP construct
- `MODEL` — a data-carrying object
- `SCHEMA` — a structural definition

Path is a **positional reference**, not a data container. It has unique properties (`folders`, `associated_file_id`, `layer_depth`) and methods (`to_relative_string`, `append_folder`, `set_file`) that no other entity shares.

**2. Path is a cross-cutting concern**

Path is depended upon by `FileSystemRegistry`, and it depends on `VersionedMixin`. It participates in system-wide operations:
- Layer assignment (`Layer.depth` is derived from path depth)
- Diff detection (paths change between scans)
- Cache keying (PathCacheStore keys on absolute_path)
- Cross-platform normalization (Windows vs POSIX)

A dedicated `NodeType` enables targeted queries:
```
# Without PATH type:
MATCH (n:TaxonomyNode {node_type: "class", domain: "entity"})
# ...then filter by name = "Path" — unreliable

# With PATH type:
MATCH (n:TaxonomyNode)-[:has_node_type]->(:NodeType {name: "path"})
# — precise, indexed
```

**3. AbsolutePath and RelativePath are natural subtypes**

Path has two forms that behave differently:
- **AbsolutePath** — rooted at filesystem root, starts with `/` or `C:\`
- **RelativePath** — relative to a starting point, no leading separator

Both share the core path structure but differ in resolution semantics. Modeling these as separate concepts is cleaner than making them properties or flags on a single `Path` class.

**4. Cache Model depends on path semantics**

The PathCacheStore (spec 01, category 1) needs to distinguish between:
- Known absolute paths (disk-backed, persisted in Kuzu)
- New paths discovered during scan (not yet persisted)
- Relative paths computed from starting point

If `Path` had its own `NodeType`, the cache's `seed_from_kuzu()` could use a targeted query:
```sql
MATCH (p:Path) RETURN p.absolute_path, p.relative_path, p.path_hash, p.id
```

### Arguments Against: NO

**1. Path can be modeled as CLASS with path-specific properties**

Current modeling is correct: `Path` is a `CLASS` that inherits from `VersionedMixin`. Adding a new `NodeType` increases enum surface area and requires updating all taxonomy-graph-storage DDL (enum population, relation tables).

**2. Adding a NodeType is a cross-cutting change**

Changing `NodeType` in `core.py` ripples through:
- Kuzu schema (new enum value in `NodeType` table)
- `TaxonomyGraphStorageStage` enum population
- FAISS index (node_type is a label field)
- Taxonomy loader items
- Any code that switches on `NodeType`

**3. Path may not warrant its own filtering axis**

If Path entities are always queried by UUID or name (never by node_type alone), the classification is unused overhead. The current `NodeType.CLASS` filter already captures path nodes if combined with domain check.

---

## Proposed Resolution

### Recommended: ADD `NodeType.PATH`

The cross-cutting concern argument outweighs the complexity cost. Path is fundamental enough that it deserves first-class type status. However, the scope of change must be explicitly bounded.

> **Note:** `FileNode` was renamed to `ContentNode` as part of this change. `FileSystemNode.absolute_path` (string property) was **removed** — replaced by `ASSOCIATED_WITH → AbsolutePath` graph edge. `Path.associated_file_id` was reversed: now `ContentNode --[ASSOCIATED_WITH]--> AbsolutePath`.

### Planned TaxonomyNode for `Path`

```python
# New NodeType enum value
NodeType.PATH = "path"

# Revised Path node — KEY CHANGE: node_type=NodeType.PATH
path_entity = g.add_node(TaxonomyNode(
    name="Path",
    node_type=NodeType.PATH,          # Changed from CLASS
    domain=DomainType.ENTITY,
    source_file="System_Entities/20_path_entity.md",
    parent_id=entities_domain.id,
    status=Status.DOCUMENTED,
    properties=[
        "absolute_path",              # Normalized OS path
        "relative_path",              # Relative from starting point
        "path_hash",                  # SHA256 of absolute_path
        "folders",                    # List of folder components
        "associated_file_id",         # UUID of FileSystemNode if file
        "layer_depth",                # Integer depth
        "is_directory",               # Bool
        "last_observed",              # Unix timestamp
    ],
    methods=[
        "to_relative_string",
        "append_folder",
        "set_file",
        "clear_file",
        "to_absolute",
        "to_platform_path",           # Convert to current OS format
        "normalize",                  # Canonical form with separators
    ],
))
g.add_relation(path_entity.id, versioned_mixin.id, RelationType.INHERITS)
```

### New: `AbsolutePath` Node

```python
# AbsolutePath — extends Path
absolute_path_entity = g.add_node(TaxonomyNode(
    name="AbsolutePath",
    node_type=NodeType.PATH,
    domain=DomainType.ENTITY,
    source_file="System_Entities/20_path_entity.md",
    parent_id=entities_domain.id,
    status=Status.PLANNED,
    properties=[
        "absolute_path", "path_hash", "filesystem_root",
        "drive_letter",              # Windows: "C:", POSIX: None
        "segments",                  # Split path components
        "exists",                    # Whether path exists on disk
    ],
    methods=[
        "to_relative",
        "resolve_symlinks",
        "get_parent",
        "join",
        "exists_on_disk",
    ],
))
g.add_relation(absolute_path_entity.id, path_entity.id, RelationType.INHERITS)
```

### New: `RelativePath` Node

```python
# RelativePath — extends Path
relative_path_entity = g.add_node(TaxonomyNode(
    name="RelativePath",
    node_type=NodeType.PATH,
    domain=DomainType.ENTITY,
    source_file="System_Entities/20_path_entity.md",
    parent_id=entities_domain.id,
    status=Status.PLANNED,
    properties=[
        "relative_path", "base_path",        # What it's relative to
        "segments", "depth",
        "traversal",                         # Up-levels (..) count
    ],
    methods=[
        "to_absolute",
        "resolve_from_base",
        "normalize_dot_segments",
    ],
))
g.add_relation(relative_path_entity.id, path_entity.id, RelationType.INHERITS)
```

### Relationships

```
 AbsolutePath ---> Path (INHERITS)
 RelativePath ---> Path (INHERITS)
 Path ----------> VersionedMixin (INHERITS)
 Path ----------> FileSystemRegistry (DEPENDS_ON ← reverse: registry depends on path)
 AbsolutePath ---> FileSystemNode (ASSOCIATED_WITH)
```

A new relation `ASSOCIATED_WITH` is proposed (or reuse `DEPENDS_ON` for Phase 1):

```python
RelationType.ASSOCIATED_WITH = "associated_with"  # NEW
```

### Impact: FileSystemNode ↔ Path Bridge

`FileSystemNode` previously carried `absolute_path` as a string property (since removed). With Path as a NodeType:

```
 FileSystemNode.absolute_path  (string, current)
         |
         | migrate
         v
 FileSystemNode --[has_path]--> Path --[or is_a]--> AbsolutePath
```

This creates a graph edge instead of a string property, enabling graph traversal:
```sql
MATCH (f:FileSystemNode)-[:has_path]->(p:AbsolutePath)
RETURN f.name, p.absolute_path, p.path_hash
```

---

## Changes Applied

All changes below have been implemented (C-06 completed):

### File: `taxonomy/core.py`

```python
class NodeType(str, Enum):
    ...
    PATH = "path"               # Added
```

Also added:
```python
class RelationType(str, Enum):
    ...
    ASSOCIATED_WITH = "associated_with"  # Added
```

### File: `taxonomy/main.py`

1. `path_entity` node_type changed from `NodeType.CLASS` → `NodeType.PATH`
2. `AbsolutePath` and `RelativePath` nodes added as `NodeType.PATH`
3. `ASSOCIATED_WITH` relationship added from FileSystemNode → Path
4. `FileNode` renamed to `ContentNode` (simultaneous change)
5. `FileSystemNode.absolute_path` property **removed** (replaced by graph edge)
6. `Path.associated_file_id` direction **reversed**: now `ContentNode --[ASSOCIATED_WITH]--> AbsolutePath`

### File: `adapters/stages/taxonomy_graph_storage.py`

No DDL changes needed — `NodeType` enum population is dynamic.

### File: `adapters/stages/taxonomy_load.py`

No changes needed.

### File: `docs/System_Entities/*.md`

Entity docs updated: Path is now primary, ContentNode replaces FileNode, relationship descriptions updated.

---

## Migration Plan (Completed)

| Step | Description | Effort | Risk | Status |
|------|-------------|--------|------|--------|
| 1 | Add `NodeType.PATH` to enum | 1 line | None | ✅ Done |
| 2 | Add `AbsolutePath` and `RelativePath` nodes to taxonomy | 40 lines | Low | ✅ Done |
| 3 | Change existing `Path` node_type from CLASS to PATH | 1 line | Low | ✅ Done |
| 4 | Add `ASSOCIATED_WITH` rel + hierarchy | 5 lines | Low | ✅ Done |
| 5 | Rename `FileNode` → `ContentNode` | 1 line | Low | ✅ Done |
| 6 | Remove `FileSystemNode.absolute_path` property | 1 line | Low | ✅ Done |
| 7 | Reverse `Path.associated_file_id` → `ContentNode→AbsolutePath` | 2 lines | Low | ✅ Done |
| 8 | Update entity docs for new taxonomy | ~5 files | Low | ✅ Done |

All steps completed. No further migration work needed.

## Conclusion

`Path` is now its own `NodeType.PATH`. The change enables:
- Targeted Kuzu queries for cache seeding
- Cleaner distinction between AbsolutePath and RelativePath
- Graph traversal from FileSystemNode to Path via ASSOCIATED_WITH relationships
- Semantic filtering in the Cache Model and Query Pipeline

### Cache Model Implications

With `NodeType.PATH` established, Path nodes live in the **Nodes** cache category, not a separate Path cache category. All TaxonomyNode objects (Path, AbsolutePath, RelativePath included) are stored in `NodeCacheStore`, indexed by UUID with a secondary `by_path` index on path string.

- `NodeCacheStore.get_node_by_path(path)` replaces any `PathCacheStore` call
- No separate `PathCacheStore` exists in the corrected design
- Kuzu seeding for path nodes uses: `MATCH (n:TaxonomyNode)-[:has_node_type]->(:NodeType {name: "path"})`
- `FileNode` is now `ContentNode` — better reflecting its content-carrying role
- `FileSystemNode.absolute_path` is gone — uses graph edge traversal instead
