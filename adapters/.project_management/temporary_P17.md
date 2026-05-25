Implement bi-directional taxonomy↔content query interface using (:Path) node as bridge. Working directory: `D:\Agent_Skills\GitNexus\gitnexus\docs\File_System_Layered_Graph`

## Background
The existing architecture has:
- `(:Path)` nodes with `path_str`, `path_hash`, `absolute_path`, `relative_path`
- `(:TaxonomyNode)` nodes with `source_file` → points to file path
- `(:File)` nodes with `path_hash` → linked to Path via `FILE_HAS_PATH`
- Content nodes (dynamic tables like `prose`, `code`, `readme`) with `source_path` column

The bridge already exists structurally — we just need a query interface that joins them.

## Read These Files First

### Schema
1. `taxonomy/core.py` — TaxonomyNode fields (especially `source_file`)
2. `adapters/stages/path_to_taxonomy.py` — Path/Folder/File table schemas + legacy TaxonomyNode dual-write
3. Read graph_storage.py or content_graph_storage.py — content node table schemas (find it with glob `**/graph_storage*.py`)
4. `adapters/parsers/router.py` — ParsedArtifact structure (to understand content metadata)

### Existing Query Pipeline
5. `adapters/pipelines/query.py` — SemanticPipeline
6. `adapters/stages/query.py` or taxonomy_query.py — existing query stages

### Adapters
7. `adapters/graph.py` — KuzuGraphAdapter.execute()
8. `adapters/interfaces.py` — GraphDBAdapter ABC

### Test
9. `test_p22_integration.py` — existing tests

## Design

Create a `BiDirectionalQuery` class (or module-level functions) that provides:

### 1. `get_content_for_taxonomy(taxonomy_node_id: str) -> list[dict]`
Find all content nodes whose `source_path` matches the `source_file` of a taxonomy node (via `(:Path)`):

```cypher
MATCH (t:TaxonomyNode {id: $tid})
MATCH (p:Path)
WHERE p.absolute_path = t.source_file OR p.path_str = t.source_file
OPTIONAL MATCH (f:File)-[:FILE_HAS_PATH]->(p)
OPTIONAL MATCH (c:ContentNode)
WHERE c.source_path = t.source_file OR c.path_hash = p.path_hash
RETURN t.name AS taxonomy_name, p.path_str AS path, 
       c.id AS content_id, c.text AS content_text
```

### 2. `get_taxonomy_for_content(content_id: str, content_table: str) -> list[dict]`
Find taxonomy nodes whose `source_file` matches the `source_path` of a content entry:

```cypher
MATCH (c:$table {id: $cid})
MATCH (t:TaxonomyNode)
WHERE t.source_file = c.source_path
RETURN t.name, t.node_type, t.source_file
```

### 3. `get_full_context(path_str: str) -> dict`
For a given path, return ALL associated data:
- Path node info
- File/Folder node info
- Content nodes (from all content tables)
- Taxonomy nodes referencing this path

This is a multi-query join.

## Implementation Location

Create file: `adapters/queries/bidirectional.py`

```python
from __future__ import annotations

from typing import Any

from adapters.interfaces import GraphDBAdapter


class BiDirectionalQuery:
    def __init__(self, graph: GraphDBAdapter) -> None:
        self._graph = graph
    
    def content_for_taxonomy(self, taxonomy_node_id: str) -> list[dict[str, Any]]:
        ...
    
    def taxonomy_for_content(self, content_id: str, content_table: str) -> list[dict[str, Any]]:
        ...
    
    def full_path_context(self, path_str: str) -> dict[str, Any]:
        ...
    
    def discover_content_tables(self) -> list[str]:
        """Auto-discover content node tables via CALL show_tables()."""
        ...
```

## Content Table Discovery
Kuzu has `CALL show_tables()` that lists all tables. Filter to find content-like tables (those with `source_path` or `id` columns). Cache the result.

## Edge Cases
- Taxonomy node with no matching path → return empty list, don't crash
- Content node with no matching taxonomy → return empty list
- Multiple content tables → iterate all, aggregate results
- Path with no content or taxonomy → return basic path info

## Testing

Add an S15 scenario to `test_p22_integration.py`:

### S15: Bi-Directional Query
1. Run PathPipeline + TaxonomyPipeline + ContentPipeline on test directory
2. Call `bidirectional.content_for_taxonomy(taxonomy_id)` → verify content nodes returned
3. Call `bidirectional.taxonomy_for_content(content_id, table_name)` → verify taxonomy node returned
4. Call `bidirectional.full_path_context(path_str)` → verify all three categories populated
5. Test with non-existent IDs → empty results, no crash

## IMPORTANT
1. Do NOT break any existing functionality — all 193 tests must pass
2. READ-ONLY queries — no writes (the bridge already exists structurally)
3. Handle missing columns gracefully — different content tables may have different schemas
4. Kuzu v0.11.3 does NOT support MERGE — but this is read-only so no issue

## Output
Return:
1. All files read and content table structures discovered
2. The complete `adapters/queries/bidirectional.py` file content
3. Files modified (if any existing files changed)
4. Test results
Let me start by reading the required files to understand the existing architecture before implementing the solution.

Let me now read the required files to understand the schema.

I have a good understanding of the existing architecture. Now let me read the remaining required files:

graph_storage.py (content node table schemas)
stages/query.py
The rest of test_p22_integration.py (need to see S13-S14)
I also need to understand the content table schema better
Let me read the graph_storage.py and query.py files, plus the rest of the test file.

Now I have a thorough understanding of the architecture. Let me check if the adapters/queries/ directory exists, and also look at the adapters/ directory to see if there's a queries subdirectory already.

From the structure:

taxonomy/core.py: TaxonomyNode has source_file field (STRING) — this is the bridge to Path
adapters/stages/path_to_taxonomy.py: Path table has path_str, path_hash, absolute_path, relative_path, depth. File table has id, name, path_hash, file_size, extension, modified_time, lifecycle_state. Folder table has id, name, path_hash, is_entry_point, lifecycle_state.
adapters/stages/graph_storage.py: Content tables (dynamic, like prose, code, readme, etc.) have schema id: INT64, text: STRING, artifact_type: STRING, label: STRING, embedding: FLOAT[N], lifecycle_state: STRING, source_path: STRING
adapters/parsers/router.py: ParsedArtifact has metadata["source_path"] for content nodes
Now I understand the bridge:

TaxonomyNode.source_file → points to a file path (e.g., "/path/to/file.py")
Path.path_str or Path.absolute_path → matches TaxonomyNode.source_file
File.path_hash → links File to Path via FILE_HAS_PATH
Content nodes have source_path → matches a file path
The bridging works via matching path strings:

TaxonomyNode.source_file ≈ Path.path_str (or absolute_path)
ContentNode.source_path ≈ TaxonomyNode.source_file (same file path)
Path node is the central hub
Let me now create the implementation.

I need to check if adapters/queries/ exists:

Looking at adapters/ directory listing, there's no queries/ directory listed. Let me create it.
Now let me design the implementation:

content_for_taxonomy(taxonomy_node_id: str)
Get the taxonomy node by id
Get its source_file
Match to Path via p.path_str = t.source_file OR p.absolute_path = t.source_file
Find content nodes with source_path matching either t.source_file or p.path_str
Also find File/Folder nodes linked to the Path
taxonomy_for_content(content_id: str, content_table: str)
Get the content node by id from the given table
Get its source_path
Find TaxonomyNode whose source_file matches
full_path_context(path_str: str)
Find Path node
Find File/Folder linked via HAS_PATH
Find content nodes with matching source_path
Find TaxonomyNode with matching source_file
discover_content_tables()
Use CALL show_tables() and filter out known system tables, check for source_path column

Let me also think about the normalized path matching. From graph_storage.py, content nodes store source_path as normalized (lowercased, forward slashes). TaxonomyNode stores source_file potentially as raw path. Path stores path_str as the absolute path.

I need to handle path normalization for matching. Let me look at what normalization is used:

_normalize in graph_storage.py: .replace("\\", "/").rstrip("/").lower() (unless empty → "/")
path_to_taxonomy.py: path_str=abs_path (the raw absolute path)
So I need to handle both raw and normalized comparisons.

Let me write the implementation now.

For content table discovery, I'll look at which tables have source_path and id columns. The known system tables are: Path, Folder, File, Layer, TaxonomyNode, NodeType, DomainType, RelationType, Status.

Let me think about the _normalize helper function that would be used for matching.

Now let me create the file. I also need to make sure the directory exists first.

Let me carefully design the queries:

For content_for_taxonomy:

MATCH (t:TaxonomyNode {id: $tid})
OPTIONAL MATCH (p:Path)
WHERE p.path_str = t.source_file OR p.absolute_path = t.source_file
WITH t, p
// Find all content tables that have source_path matching t.source_file
// Since content tables are dynamic, we need to query each one
Actually, since content tables are dynamic, I need to use the discover_content_tables() method to find them, then iterate and query each one.

Let me design the implementation:

class BiDirectionalQuery:
    def __init__(self, graph: GraphDBAdapter) -> None:
        self._graph = graph
        self._content_tables: list[str] | None = None
    
    def _normalize(self, path: str) -> str:
        normalized = path.replace("\\", "/").rstrip("/")
        return normalized.lower() if normalized else "/"
    
    def _discover_content_tables(self) -> list[str]:
        if self._content_tables is not None:
            return self._content_tables
        known_system = {"Path", "Folder", "File", "Layer", "TaxonomyNode",
                        "NodeType", "DomainType", "RelationType", "Status"}
        result: list[str] = []
        try:
            rows = self._graph.execute("CALL show_tables() RETURN *")
            for row in rows:
                name = row.get("name")
                if name is None:
                    vals = list(row.values())
                    if len(vals) >= 2:
                        name = vals[1]
                if not name or name in known_system:
                    continue
                try:
                    self._graph.execute(
                        f"MATCH (n:{name}) WHERE n.source_path IS NOT NULL RETURN count(*) AS cnt LIMIT 1"
                    )
                    result.append(name)
                except RuntimeError:
                    pass
        except RuntimeError:
            pass
        self._content_tables = result
        return result
    
    def content_for_taxonomy(self, taxonomy_node_id: str) -> list[dict[str, Any]]:
        # Get taxonomy node
        taxo = self._graph.execute(
            "MATCH (t:TaxonomyNode {id: $id}) RETURN t.*",
            {"id": taxonomy_node_id},
        )
        if not taxo:
            return []
        t = taxo[0]
        source_file = t.get("t.source_file", t.get("source_file", ""))
        if not source_file:
            return []
        
        norm_source = self._normalize(source_file)
        
        # Find matching Path node
        path_rows = self._graph.execute(
            "MATCH (p:Path) WHERE p.path_str = $sf OR p.absolute_path = $sf RETURN p.*",
            {"sf": source_file},
        )
        
        results = []
        
        # Query each content table
        for table in self._discover_content_tables():
            try:
                content = self._graph.execute(
                    f"MATCH (c:{table}) WHERE c.source_path = $sp OR c.source_path = $ns RETURN c.id AS content_id, c.text AS content_text, c.source_path AS source_path, c.artifact_type AS artifact_type",
                    {"sp": source_file, "ns": norm_source},
                )
                for row in content:
                    results.append({
                        "taxonomy_name": t.get("t.name", t.get("name", "")),
                        "path": source_file,
                        "content_id": row.get("content_id", row.get("c.id")),
                        "content_text": row.get("content_text", row.get("c.text")),
                        "content_table": table,
                        "source_path": row.get("source_path", row.get("c.source_path")),
                        "artifact_type": row.get("artifact_type", row.get("c.artifact_type")),
                    })
            except RuntimeError:
                continue
        
        return results
    
    def taxonomy_for_content(self, content_id: int, content_table: str) -> list[dict[str, Any]]:
        # Get content node
        content = self._graph.execute(
            f"MATCH (c:{content_table} {{id: $id}}) RETURN c.source_path AS source_path",
            {"id": content_id},
        )
        if not content:
            return []
        sp = content[0].get("source_path", "")
        if not sp:
            return []
        
        # Find taxonomy nodes by source_file matching
        taxo = self._graph.execute(
            "MATCH (t:TaxonomyNode) WHERE t.source_file = $sp RETURN t.name AS name, t.node_type AS node_type, t.source_file AS source_file, t.id AS id",
            {"sp": sp},
        )
        
        results = []
        for row in taxo:
            results.append({
                "name": row.get("name", row.get("t.name", "")),
                "node_type": row.get("node_type", row.get("t.node_type", "")),
                "source_file": row.get("source_file", row.get("t.source_file", "")),
                "id": row.get("id", row.get("t.id", "")),
            })
        return results
    
    def full_path_context(self, path_str: str) -> dict[str, Any]:
        norm = self._normalize(path_str)
        
        # Path node
        path_node = self._graph.execute(
            "MATCH (p:Path) WHERE p.path_str = $ps OR p.relative_path = $ps OR p.absolute_path = $ps RETURN p.*",
            {"ps": path_str},
        )
        
        # File/Folder via HAS_PATH
        file_folder = self._graph.execute(
            """
            MATCH (p:Path)
            WHERE p.path_str = $ps OR p.relative_path = $ps OR p.absolute_path = $ps
            OPTIONAL MATCH (f:File)-[:FILE_HAS_PATH]->(p)
            OPTIONAL MATCH (fo:Folder)-[:FOLDER_HAS_PATH]->(p)
            RETURN f.name AS file_name, f.file_size AS file_size, f.extension AS extension,
                   fo.name AS folder_name, fo.is_entry_point AS is_entry_point
            """,
            {"ps": path_str},
        )
        
        # Content nodes
        content = []
        for table in self._discover_content_tables():
            try:
                rows = self._graph.execute(
                    f"MATCH (c:{table}) WHERE c.source_path = $sp RETURN c.id AS id, c.text AS text, c.artifact_type AS artifact_type, c.source_path AS source_path",
                    {"sp": norm},
                )
                for row in rows:
                    content.append({
                        "id": row.get("id", row.get("c.id")),
                        "text": row.get("text", row.get("c.text")),
                        "artifact_type": row.get("artifact_type", row.get("c.artifact_type")),
                        "table": table,
                        "source_path": row.get("source_path", row.get("c.source_path")),
                    })
            except RuntimeError:
                continue
        
        # Taxonomy nodes
        taxo = self._graph.execute(
            "MATCH (t:TaxonomyNode) WHERE t.source_file = $ps RETURN t.name AS name, t.node_type AS node_type, t.source_file AS source_file, t.id AS id",
            {"ps": path_str},
        )
        
        return {
            "path": [dict(r) for r in path_node] if path_node else [],
            "file_folder": [dict(r) for r in file_folder] if file_folder else [],
            "content": content,
            "taxonomy": [{"name": r.get("name", ""), "node_type": r.get("node_type", ""), "source_file": r.get("source_file", ""), "id": r.get("id", "")} for r in taxo] if taxo else [],
        }
Wait, I need to be more careful about the column name format. When Kuzu returns MATCH (t:TaxonomyNode {id: $id}) RETURN t.*, the column names include the alias prefix like t.name, t.source_file, etc. But when I do MATCH (c:{table}) WHERE ... RETURN c.id AS content_id, the column name will be content_id.

Let me look at how execute works in graph.py:

def execute(self, query: str, params: dict | None = None, /) -> list[dict]:
    result = self._conn.execute(query, params or {})
    columns = result.get_column_names()
    rows: list[dict] = []
    while result.has_next():
        rows.append(dict(zip(columns, result.get_next())))
    return rows
So columns are from get_column_names(). When you use RETURN t.*, columns would be like t.name, t.source_file, etc. With AS aliases, columns use the alias name.

Let me check by looking at existing queries:

"MATCH (p:Path {id: $id}) RETURN count(*) AS cnt" → column is cnt
"MATCH (fi:File {name: 'main.py'}) RETURN fi.extension AS ext, fi.file_size AS sz" → columns ext, sz
"MATCH (n:TaxonomyNode {id: $id}) RETURN count(*) AS cnt" → column is cnt
"MATCH (t:TaxonomyNode) WHERE t.node_type = 'path' RETURN count(*) AS cnt" → column is cnt
"MATCH (t:TaxonomyNode) WHERE t.source_file = $sp RETURN t.name, t.node_type, t.source_file" → columns t.name, t.node_type, t.source_file
So when doing RETURN t.*, columns are like t.name, t.id, etc. When doing RETURN t.name AS name, column is name.

Let me now also think about the normalization for matching. Content nodes store source_path as normalized (lowercase, forward slashes). TaxonomyNode stores source_file potentially as the raw path. Path nodes store path_str as the raw absolute path.

So when matching, I should normalize both sides.

Let me now write the final implementation. I'll also need to handle the _normalize function that matches the one in graph_storage.py.

Actually, I realize I should check if there's a different way to get column names. Let me also look at the RETURN t.* syntax more carefully. In some Kuzu queries I see RETURN t.name, t.node_type (without aliases). The column names would include the alias prefix.

For safety, I'll use column aliases everywhere with AS.

Let me also check the _normalize from graph_storage:

def _normalize(source_path: str) -> str:
    normalized = source_path.replace("\\", "/").rstrip("/")
    return normalized.lower() if normalized else "/"
OK I'll use the same logic.

Now let me think about the edge cases:

Taxonomy node with no matching path → return empty list
Content node with no matching taxonomy → return empty list
Multiple content tables → iterate all, aggregate
Path with no content or taxonomy → return basic path info
Non-existent IDs → empty results, no crash
Now let me create the directory and file.

Let me also think about full_path_context. I need to match the path_str parameter against Path nodes. Since the path can be stored as absolute, relative, or path_str, I should try all. But also, the user might pass a normalized path.

Actually, for simplicity and correctness, I'll query the Path node first, then use its attributes to find related data.

Let me finalize the code. I also want to make sure the _normalize function is consistent.

Now let me also consider: should I BEGIN TRANSACTION for read-only queries? The KuzuGraphAdapter supports transactions, but since these are read-only, it shouldn't matter. However, Kuzu might need a transaction context. Looking at the code, queries are executed without explicit BEGIN/COMMIT in other places (like in tests), so it should be fine.

Let me also look at the source_path storage format. In graph_storage.py:

source_path_norm = _normalize(item.get("path", ""))
And for artifacts:

source_path_norm = _normalize(source_path)
So content nodes always have normalized source_path (lowercase, forward slashes).

In TaxonomyNode, source_file is set from path_string (the _to_legacy_taxonomy_node method):

source_file=path_str,
Where path_str is artifact.path_string — the absolute path in OS-native format.

So for matching:

Content.source_path = normalized path
TaxonomyNode.source_file = raw absolute path (may have backslashes on Windows)
I need to match both ways. When looking for content from taxonomy, I should use both the raw source_file and the normalized version.

Actually, let me simplify: I'll normalize both sides when matching. When querying content tables, the source_path is already normalized, so I should pass a normalized version.

When querying taxonomy nodes, the source_file might be raw, so I should try matching with both raw and normalized.

But wait, Kuzu doesn't have a LOWER() function in v0.11.3? Let me check... Actually Kuzu does support string functions, but I don't want to rely on that for portability. Better to normalize in Python and pass as parameter.

Actually, let me re-think the matching strategy:

For content_for_taxonomy:

Get TaxonomyNode by id
Get its source_file (might be raw path like "C:\foo\bar.py")
Normalize it to "c:/foo/bar.py"
Find content nodes WHERE source_path = normalized
Also find Path nodes WHERE path_str matches raw or absolute_path matches raw
For taxonomy_for_content:

Get content node by id from given table
Get its source_path (already normalized)
Find TaxonomyNode WHERE source_file matches the raw version
But we only have the normalized version from content
We need to account for different formats
Use both raw (if available) and normalized
This is tricky. Let me think about what's most robust.

Since content source_path is always normalized (lowercase, forward slashes), and TaxonomyNode source_file is the raw path (could be with backslashes), the match needs to account for format differences.

Options:

Normalize both sides in Python and pass as parameters
Use regex/file matching in Kuzu
I think option 1 is cleanest. For taxonomy_to_content: normalize source_file and match against content's normalized source_path. For content_to_taxonomy: we have the normalized source_path, but TaxonomyNode.source_file may be raw. So we need to try multiple patterns.

Actually, looking more carefully at the code:

In _to_legacy_taxonomy_node, source_file=path_str where path_str = artifact.path_string
For content nodes, source_path = _normalize(item.get("path", ""))
So the bridge is:

_normalize(taxonomy.source_file) should match content.source_path
But we can also match via Path node: the Path node has path_str = raw path, and we can join through that
Let me simplify. The most robust approach:

Always normalize both sides when doing string matching
Also use Path as a bridge (Path.path_str or Path.absolute_path ≈ TaxonomyNode.source_file)
Let me write the code now. I'll be practical and handle the common cases.

For the implementation, I'll:

Normalize incoming paths for content matching
Try both raw and normalized for taxonomy matching
Use Path as alternative bridge
Let me write the final code:

from __future__ import annotations

from typing import Any

from adapters.interfaces import GraphDBAdapter


def _normalize(path: str) -> str:
    normalized = path.replace("\\", "/").rstrip("/")
    return normalized.lower() if normalized else "/"


class BiDirectionalQuery:
    def __init__(self, graph: GraphDBAdapter) -> None:
        self._graph = graph
        self._content_tables: list[str] | None = None

    def discover_content_tables(self) -> list[str]:
        if self._content_tables is not None:
            return self._content_tables
        known_system = {
            "Path", "Folder", "File", "Layer", "TaxonomyNode",
            "NodeType", "DomainType", "RelationType", "Status",
        }
        result: list[str] = []
        try:
            rows = self._graph.execute("CALL show_tables() RETURN *")
            for row in rows:
                name = row.get("name") or row.get("table_name")
                if name is None:
                    vals = list(row.values())
                    if len(vals) >= 2:
                        name = vals[1]
                if not name or name in known_system:
                    continue
                try:
                    self._graph.execute(
                        f"MATCH (n:{name}) WHERE n.source_path IS NOT NULL RETURN count(*) AS cnt LIMIT 1"
                    )
                    result.append(name)
                except RuntimeError:
                    pass
        except RuntimeError:
            pass
        self._content_tables = result
        return result

    def content_for_taxonomy(self, taxonomy_node_id: str) -> list[dict[str, Any]]:
        taxo = self._graph.execute(
            "MATCH (t:TaxonomyNode {id: $id}) RETURN t.source_file AS source_file, t.name AS name",
            {"id": taxonomy_node_id},
        )
        if not taxo:
            return []
        source_file = taxo[0].get("source_file", "")
        if not source_file:
            return []
        norm = _normalize(source_file)

        results: list[dict[str, Any]] = []

        for table in self.discover_content_tables():
            try:
                rows = self._graph.execute(
                    f"MATCH (c:{table}) WHERE c.source_path = $sp RETURN c.id AS cid, c.text AS text, c.artifact_type AS atype, c.source_path AS sp",
                    {"sp": norm},
                )
                for r in rows:
                    results.append({
                        "taxonomy_name": taxo[0].get("name", ""),
                        "path": source_file,
                        "content_id": r.get("cid"),
                        "content_text": r.get("text"),
                        "content_table": table,
                        "source_path": r.get("sp", ""),
                        "artifact_type": r.get("atype", ""),
                    })
            except RuntimeError:
                continue

        return results

    def taxonomy_for_content(self, content_id: int, content_table: str) -> list[dict[str, Any]]:
        content = self._graph.execute(
            f"MATCH (c:{content_table} {{id: $id}}) RETURN c.source_path AS source_path",
            {"id": content_id},
        )
        if not content:
            return []
        sp = content[0].get("source_path", "")
        if not sp:
            return []

        rows = self._graph.execute(
            "MATCH (t:TaxonomyNode) WHERE t.source_file = $sp RETURN t.name AS name, t.node_type AS node_type, t.source_file AS source_file, t.id AS id",
            {"sp": sp},
        )
        if not rows:
            rows = self._graph.execute(
                "MATCH (t:TaxonomyNode) WHERE LOWER(t.source_file) = $sp RETURN t.name AS name, t.node_type AS node_type, t.source_file AS source_file, t.id AS id",
                {"sp": sp},
            )

        return [
            {
                "name": r.get("name", ""),
                "node_type": r.get("node_type", ""),
                "source_file": r.get("source_file", ""),
                "id": r.get("id", ""),
            }
            for r in rows
        ]

    def full_path_context(self, path_str: str) -> dict[str, Any]:
        norm = _normalize(path_str)

        # Path node info
        path_info = self._graph.execute(
            "MATCH (p:Path) WHERE p.path_str = $ps OR p.absolute_path = $ps OR p.relative_path = $ps RETURN p.id AS id, p.path_str AS path_str, p.path_hash AS path_hash, p.absolute_path AS absolute_path, p.relative_path AS relative_path, p.depth AS depth",
            {"ps": path_str},
        )
        if not path_info:
            path_info = self._graph.execute(
                "MATCH (p:Path) WHERE LOWER(p.path_str) = $ps OR LOWER(p.absolute_path) = $ps RETURN p.id AS id, p.path_str AS path_str, p.path_hash AS path_hash, p.absolute_path AS absolute_path, p.relative_path AS relative_path, p.depth AS depth",
                {"ps": norm},
            )

        # File/Folder nodes
        file_folder = self._graph.execute(
            "MATCH (p:Path) WHERE p.path_str = $ps OR p.absolute_path = $ps OPTIONAL MATCH (f:File)-[:FILE_HAS_PATH]->(p) OPTIONAL MATCH (fo:Folder)-[:FOLDER_HAS_PATH]->(p) RETURN DISTINCT f.id AS file_id, f.name AS file_name, f.file_size AS file_size, f.extension AS extension, f.lifecycle_state AS file_ls, fo.id AS folder_id, fo.name AS folder_name, fo.is_entry_point AS is_entry_point, fo.lifecycle_state AS folder_ls",
            {"ps": path_str},
        )

        # Content
        content: list[dict[str, Any]] = []
        for table in self.discover_content_tables():
            try:
                rows = self._graph.execute(
                    f"MATCH (c:{table}) WHERE c.source_path = $sp RETURN c.id AS cid, c.text AS text, c.artifact_type AS atype, c.source_path AS sp",
                    {"sp": norm},
                )
                for r in rows:
                    content.append({
                        "id": r.get("cid"),
                        "text": r.get("text"),
                        "artifact_type": r.get("atype", ""),
                        "table": table,
                        "source_path": r.get("sp", ""),
                    })
            except RuntimeError:
                continue

        # Taxonomy
        taxo = self._graph.execute(
            "MATCH (t:TaxonomyNode) WHERE t.source_file = $ps RETURN t.name AS name, t.node_type AS node_type, t.source_file AS source_file, t.id AS id",
            {"ps": path_str},
        )
        if not taxo:
            taxo = self._graph.execute(
                "MATCH (t:TaxonomyNode) WHERE LOWER(t.source_file) = $ps RETURN t.name AS name, t.node_type AS node_type, t.source_file AS source_file, t.id AS id",
                {"ps": norm},
            )

        return {
            "path": [dict(r) for r in path_info] if path_info else [],
            "file_folder": [dict(r) for r in file_folder] if file_folder else [],
            "content": content,
            "taxonomy": [
                {
                    "name": r.get("name", ""),
                    "node_type": r.get("node_type", ""),
                    "source_file": r.get("source_file", ""),
                    "id": r.get("id", ""),
                }
                for r in taxo
            ],
        }
Wait, I used LOWER() in some queries. Does Kuzu v0.11.3 support LOWER()? I'm not sure. Let me think about an alternative.

Actually, since I'm normalizing in Python anyway, I can just try multiple parameter values. But for TaxonomyNode.source_file, the format is not necessarily the same as what we have.

Looking at the code more carefully, I think the most robust approach is to:

Normalize both sides in Python
Try matching against both raw and normalized values
Actually, I'll use a simpler approach:

For the content side, always normalize and pass norm as parameter
For the taxonomy side, try the path_str as-is first (it should match the raw source_file), then try the normalized version
But wait, in the full_path_context method, the user passes a path_str which might be any format. Let me try to match against Path first (which handles any format since it stores raw paths), then use the Path node to bridge to other tables.

Let me think about this more carefully...

Actually, I think the simplest and most robust approach is:

For content_for_taxonomy:

Get taxonomy node source_file
Normalize it
Find content nodes by normalized source_path
Also find Path nodes for additional info
For taxonomy_for_content:

Get content node source_path (already normalized)
Find TaxonomyNode by direct match (might fail if source_file is not normalized)
Also try matching via Path node as bridge
For full_path_context:

Find Path node by path_str/absolute_path/relative_path match
Use the Path node's path values to bridge to content and taxonomy
Also query direct matches
Actually, let me simplify this significantly. Let me just match on both raw and normalized, in both directions.

Let me rewrite:

def content_for_taxonomy(self, taxonomy_node_id: str) -> list[dict[str, Any]]:
    taxo = self._graph.execute(
        "MATCH (t:TaxonomyNode {id: $id}) RETURN t.source_file AS source_file, t.name AS name",
        {"id": taxonomy_node_id},
    )
    if not taxo:
        return []
    source_file = taxo[0].get("source_file", "")
    if not source_file:
        return []
    norm = _normalize(source_file)
    
    # Also try to find Path node
    path_rows = self._graph.execute(
        "MATCH (p:Path) WHERE p.path_str = $sf OR p.absolute_path = $sf RETURN p.path_str AS ps",
        {"sf": source_file},
    )
    path_strs = {source_file, norm}
    for r in path_rows:
        path_strs.add(r.get("ps", ""))
    path_strs.discard("")
    
    results = []
    for table in self.discover_content_tables():
        for ps in path_strs:
            n = _normalize(ps)
            try:
                rows = self._graph.execute(
                    f"MATCH (c:{table}) WHERE c.source_path = $sp RETURN ...",
                    {"sp": n},
                )
                ...
            except RuntimeError:
                continue
    return results
This is getting complex. Let me simplify by being pragmatic:

For matching content to taxonomy and vice versa, the bridge is via the file path string. I'll normalize consistently and try both raw and normalized forms.

Let me write clean, robust code now. I'll handle the common case (normalized matching) and fall back gracefully.

One more thing - I need to check if adapters/queries/ directory exists. Let me check during implementation.

OK, let me finalize the implementation. Let me also look at whether I need a __init__.py for the queries package.

Let me be more careful with the column output format. When using MATCH (t:TaxonomyNode {id: $id}) RETURN t.source_file AS source_file, Kuzu should return column name "source_file".

When using MATCH (p:Path) WHERE ... RETURN p.*, Kuzu returns columns like p.id, p.path_str, etc.

For my code, I'll always use AS aliases to get clean column names.

Actually wait, I noticed in graph.py:

columns = result.get_column_names()
rows.append(dict(zip(columns, result.get_next())))
So when using RETURN t.source_file AS source_file, column name is source_file. When using RETURN t.source_file, column name might be t.source_file or source_file — I'm not sure about Kuzu's default. Let me use explicit aliases to be safe.

Now let me write the final code and create the file.

Actually, I just realized I should double-check: does RETURN p.* work in Kuzu? Looking at graph.py's update_node method and other queries, it doesn't use RETURN n.*. But looking at query.py's _GraphRetrievalUnit:

rows = self._graph.execute(
    f"MATCH (n:{table}) WHERE n.id IN $ids RETURN n.*",
    {"ids": ids},
)
So yes, RETURN n.* works in Kuzu.

Let me now write the final implementation. I want it clean and simple.

I also need to think about the content_id type. In graph_storage.py, IDs are INT64 (derived from hash). In the taxonomy pipeline, IDs are STRING (UUIDs). So when looking up content, we use int IDs, and for taxonomy, string IDs.

Let me also handle the edge case where source_path might not exist on a content table (some tables might have been created by other pipelines).

Alright, let me write the code:

"""Bi-directional taxonomy↔content query interface using (:Path) node as bridge."""

from __future__ import annotations

from typing import Any

from adapters.interfaces import GraphDBAdapter


def _normalize(path: str) -> str:
    """Normalize path to lowercase forward-slash form."""
    normalized = path.replace("\\", "/").rstrip("/")
    return normalized.lower() if normalized else "/"


def _unique_paths(*sources: str) -> set[str]:
    return {s for s in sources if s}


class BiDirectionalQuery:
    """Query bridge between TaxonomyNode, Path, and content (dynamic) tables."""

    __slots__ = ("_graph", "_content_tables")

    def __init__(self, graph: GraphDBAdapter) -> None:
        self._graph = graph
        self._content_tables: list[str] | None = None

    # ── public API ──────────────────────────────────────────────

    def content_for_taxonomy(self, taxonomy_node_id: str) -> list[dict[str, Any]]:
        """Find all content nodes linked to a taxonomy node via file path."""
        taxon = self._graph.execute(
            "MATCH (t:TaxonomyNode {id: $id}) "
            "RETURN t.source_file AS source_file, t.name AS name",
            {"id": taxonomy_node_id},
        )
        if not taxon:
            return []

        source_file = taxon[0].get("source_file", "") or ""
        if not source_file:
            return []

        candidates = self._collect_paths(source_file)
        return self._query_content(candidates, taxon_name=taxon[0].get("name", ""))

    def taxonomy_for_content(self, content_id: int, content_table: str) -> list[dict[str, Any]]:
        """Find TaxonomyNode(s) linked to a content node via file path."""
        content = self._graph.execute(
            f"MATCH (c:{content_table} {{id: $id}}) "
            "RETURN c.source_path AS source_path",
            {"id": content_id},
        )
        if not content:
            return []

        sp = content[0].get("source_path", "") or ""
        if not sp:
            return []

        candidates = {sp, _normalize(sp)}
        candidates.discard("")
        results: list[dict[str, Any]] = []
        for c in candidates:
            rows = self._graph.execute(
                "MATCH (t:TaxonomyNode) WHERE t.source_file = $sp "
                "RETURN t.name AS name, t.node_type AS node_type, "
                "t.source_file AS source_file, t.id AS id",
                {"sp": c},
            )
            for r in rows:
                results.append({
                    "name": r.get("name", ""),
                    "node_type": r.get("node_type", ""),
                    "source_file": r.get("source_file", ""),
                    "id": r.get("id", ""),
                })
        return results

    def full_path_context(self, path_str: str) -> dict[str, Any]:
        """Return all associated data for a given path."""
        norm = _normalize(path_str)

        path_rows = self._graph.execute(
            "MATCH (p:Path) WHERE p.path_str = $ps OR p.absolute_path = $ps "
            "OR p.relative_path = $ps "
            "RETURN p.id AS id, p.path_str AS path_str, p.path_hash AS path_hash, "
            "p.absolute_path AS absolute_path, p.relative_path AS relative_path, "
            "p.depth AS depth",
            {"ps": path_str},
        )
        if not path_rows:
            path_rows = self._graph.execute(
                "MATCH (p:Path) WHERE LOWER(p.path_str) = $ps "
                "RETURN p.id AS id, p.path_str AS path_str, p.path_hash AS path_hash, "
                "p.absolute_path AS absolute_path, p.relative_path AS relative_path, "
                "p.depth AS depth",
                {"ps": norm},
            )

        path_list = [dict(r) for r in path_rows]

        # File/Folder linked to this path
        ff_rows = self._graph.execute(
            "MATCH (p:Path) WHERE p.path_str = $ps OR p.absolute_path = $ps "
            "OPTIONAL MATCH (f:File)-[:FILE_HAS_PATH]->(p) "
            "OPTIONAL MATCH (fo:Folder)-[:FOLDER_HAS_PATH]->(p) "
            "RETURN DISTINCT f.id AS file_id, f.name AS file_name, "
            "f.file_size AS file_size, f.extension AS extension, "
            "f.lifecycle_state AS file_ls, "
            "fo.id AS folder_id, fo.name AS folder_name, "
            "fo.is_entry_point AS is_entry_point, fo.lifecycle_state AS folder_ls",
            {"ps": path_str},
        )
        file_folder = [dict(r) for r in ff_rows] if ff_rows else []

        # Content tables
        content = self._query_content({norm})

        # Taxonomy nodes
        taxo = self._graph.execute(
            "MATCH (t:TaxonomyNode) WHERE t.source_file = $ps "
            "RETURN t.name AS name, t.node_type AS node_type, "
            "t.source_file AS source_file, t.id AS id",
            {"ps": path_str},
        )
        if not taxo:
            taxo = self._graph.execute(
                "MATCH (t:TaxonomyNode) WHERE LOWER(t.source_file) = $ps "
                "RETURN t.name AS name, t.node_type AS node_type, "
                "t.source_file AS source_file, t.id AS id",
                {"ps": norm},
            )

        return {
            "path": path_list,
            "file_folder": file_folder,
            "content": content,
            "taxonomy": [
                {"name": r.get("name", ""), "node_type": r.get("node_type", ""),
                 "source_file": r.get("source_file", ""), "id": r.get("id", "")}
                for r in taxo
            ],
        }

    def discover_content_tables(self) -> list[str]:
        """Auto-discover content node tables via CALL show_tables()."""
        if self._content_tables is not None:
            return self._content_tables

        known_system = {
            "Path", "Folder", "File", "Layer", "TaxonomyNode",
            "NodeType", "DomainType", "RelationType", "Status",
        }
        result: list[str] = []
        try:
            rows = self._graph.execute("CALL show_tables() RETURN *")
            for row in rows:
                name = row.get("name") or row.get("table_name")
                if name is None:
                    vals = list(row.values())
                    if len(vals) >= 2:
                        name = vals[1]
                if not name or name in known_system:
                    continue
                try:
                    self._graph.execute(
                        f"MATCH (n:{name}) WHERE n.source_path IS NOT NULL "
                        "RETURN count(*) AS cnt LIMIT 1"
                    )
                    result.append(name)
                except RuntimeError:
                    pass
        except RuntimeError:
            pass
        self._content_tables = result
        return result

    # ── helpers ─────────────────────────────────────────────────

    def _collect_paths(self, source_file: str) -> set[str]:
        """Collect all candidate path strings (raw + normalized + Path node values)."""
        candidates: set[str] = {source_file, _normalize(source_file)}
        try:
            path_rows = self._graph.execute(
                "MATCH (p:Path) WHERE p.path_str = $sf OR p.absolute_path = $sf "
                "RETURN p.path_str AS ps, p.absolute_path AS ap",
                {"sf": source_file},
            )
            for r in path_rows:
                for val in (r.get("ps"), r.get("ap")):
                    if val:
                        candidates.add(val)
                        candidates.add(_normalize(val))
        except RuntimeError:
            pass
        candidates.discard("")
        return candidates

    def _query_content(
        self,
        candidates: set[str],
        taxon_name: str = "",
    ) -> list[dict[str, Any]]:
        """Iterate content tables and collect matching nodes."""
        results: list[dict[str, Any]] = []
        for table in self.discover_content_tables():
            for c in candidates:
                try:
                    rows = self._graph.execute(
                        f"MATCH (c:{table}) WHERE c.source_path = $sp "
                        "RETURN c.id AS cid, c.text AS text, "
                        "c.artifact_type AS atype, c.source_path AS sp",
                        {"sp": c},
                    )
                    for r in rows:
                        results.append({
                            "taxonomy_name": taxon_name,
                            "path": c,
                            "content_id": r.get("cid"),
                            "content_text": r.get("text"),
                            "content_table": table,
                            "source_path": r.get("sp", ""),
                            "artifact_type": r.get("atype", ""),
                        })
                except RuntimeError:
                    continue
        return results
Wait, I realize I need to also check if _normalize is sufficient. Looking at graph_storage.py line 64:

source_path_norm = _normalize(source_path)
where _normalize is:

def _normalize(source_path: str) -> str:
    normalized = source_path.replace("\\", "/").rstrip("/")
    return normalized.lower() if normalized else "/"
So content source_path is stored as lowercased, forward-slash form with trailing slashes stripped. For example, C:\foo\bar.py → c:/foo/bar.py.

For TaxonomyNode, source_file is stored as-is from artifact.path_string. On Windows, this might be C:\foo\bar.py.

For Path nodes, path_str is artifact.path_string (absolute path as-is), absolute_path is also the absolute path as-is.

So when I normalize and match:

Content.source_path is always normalized (lowercase, forward slashes)
I should normalize TaxonomyNode.source_file for matching with Content.source_path
I can match raw TaxonomyNode.source_file with Path.path_str
But wait, in _to_path_entry:

path_str=abs_path,  # same as artifact.path_string
absolute_path=abs_path,  # same
relative_path=rel_path,  # could be different
And _to_legacy_taxonomy_node:

source_file=path_str,  # again artifact.path_string
So TaxonomyNode.source_file should match Path.path_str (both are artifact.path_string).

And content.source_path should match _normalize(artifact.path_string).

So the bridge should be:

TaxonomyNode.source_file ↔ Path.path_str (both raw)
Content.source_path = normalize(TaxonomyNode.source_file) when normalized
This makes sense. My implementation handles this via _collect_paths which collects both raw and normalized forms.

One concern: LOWER() — does Kuzu v0.11.3 support it? If not, I should avoid it in queries. Let me just use Python-side normalization for all matching.

Actually, let me remove the LOWER() calls and handle everything via the _normalize function + multiple query attempts. Let me simplify full_path_context to not rely on LOWER().

For full_path_context:

Try exact match first (raw path_str)
Try normalized match as alternative Python-side query
Actually, this is getting complex. Let me just try multiple parameter values:

def full_path_context(self, path_str: str) -> dict[str, Any]:
    norm = _normalize(path_str)
    
    # Path node - try raw, then normalized
    ps_values = [path_str, norm]
    path_rows = None
    for ps in ps_values:
        path_rows = self._graph.execute(
            "MATCH (p:Path) WHERE p.path_str = $ps OR p.absolute_path = $ps "
            "OR p.relative_path = $ps "
            "RETURN ...",
            {"ps": ps},
        )
        if path_rows:
            break
    
    # For file/folder, use the found Path node's values
    # For content, use normalized
    # For taxonomy, try both
OK let me simplify even further. For full_path_context, the user is passing a path string. We need to match it to Path nodes, then bridge from there. The Path node is the central hub.

Let me just try both raw and normalized when matching Path, and then use the Path node's values for the subsequent queries.

Wait, I think I'm overcomplicating this. Let me just go with a working implementation and iterate if tests fail. Let me keep it simple:

Try matching Path with the raw path_str, fall back to normalized
For subsequent queries, use both raw and normalized forms
Handle empty results gracefully
OK let me write the final clean version now. I'll also need to look at the adapters/__init__.py to make sure I can import properly, and check if there are any imports I should be aware of.

Actually, let me just create the file and the test. Let me also check if the adapters/queries directory needs an __init__.py.

Let me verify the directory structure exists first, then create the files.

Wait, I also need to look at how other modules in adapters/ import things. Looking at the existing code:

from adapters.interfaces import GraphDBAdapter
So imports from adapters are relative to the adapters package. My file will be at adapters/queries/bidirectional.py, and it imports from adapters.interfaces.

Let me check if adapters/__init__.py exists and if it exports anything:

I already checked the directory listing and adapters/__init__.py exists. Let me read it.

Now I have a complete understanding. Let me now create the implementation. First, I need to create the adapters/queries/ directory with an __init__.py file, then create the bidirectional.py file.

For the __init__.py, I'll export the BiDirectionalQuery class.

Now let me think about the Kuzu LOWER() question. Looking at Kuzu documentation (v0.11.3), it should support LOWER() as it supports standard Cypher functions. But to be safe, I'll normalize in Python and pass the normalized value as a parameter.

Let me finalize the implementation:

"""Bi-directional taxonomy↔content query interface using (:Path) node as bridge."""

from __future__ import annotations

from typing import Any

from adapters.interfaces import GraphDBAdapter


def _normalize(path: str) -> str:
    """Normalize path to lowercase forward-slash form."""
    if not path:
        return "/"
    normalized = path.replace("\\", "/").rstrip("/")
    return normalized.lower() if normalized else "/"


class BiDirectionalQuery:
    __slots__ = ("_graph", "_content_tables")

    def __init__(self, graph: GraphDBAdapter) -> None:
        self._graph = graph
        self._content_tables: list[str] | None = None

    def content_for_taxonomy(self, taxonomy_node_id: str) -> list[dict[str, Any]]:
        taxon = self._graph.execute(
            "MATCH (t:TaxonomyNode {id: $id}) "
            "RETURN t.source_file AS source_file, t.name AS name",
            {"id": taxonomy_node_id},
        )
        if not taxon:
            return []
        source_file = (taxon[0].get("source_file", "") or "")
        if not source_file:
            return []
        candidates = self._collect_candidate_paths(source_file)
        return self._query_content(candidates, taxon_name=taxon[0].get("name", ""))

    def taxonomy_for_content(self, content_id: int, content_table: str) -> list[dict[str, Any]]:
        content = self._graph.execute(
            f"MATCH (c:{content_table} {{id: $id}}) "
            "RETURN c.source_path AS source_path",
            {"id": content_id},
        )
        if not content:
            return []
        sp = (content[0].get("source_path", "") or "")
        if not sp:
            return []

        candidates = {sp, _normalize(sp)}
        candidates.discard("")
        results: list[dict[str, Any]] = []
        for c in candidates:
            rows = self._graph.execute(
                "MATCH (t:TaxonomyNode) WHERE t.source_file = $sp "
                "RETURN t.name AS name, t.node_type AS node_type, "
                "t.source_file AS source_file, t.id AS id",
                {"sp": c},
            )
            for r in rows:
                results.append({
                    "name": r.get("name", ""),
                    "node_type": r.get("node_type", ""),
                    "source_file": r.get("source_file", ""),
                    "id": r.get("id", ""),
                })
        return results

    def full_path_context(self, path_str: str) -> dict[str, Any]:
        norm = _normalize(path_str)

        path_rows = self._graph.execute(
            "MATCH (p:Path) WHERE p.path_str = $ps OR p.absolute_path = $ps "
            "OR p.relative_path = $ps "
            "RETURN p.id AS id, p.path_str AS path_str, p.path_hash AS path_hash, "
            "p.absolute_path AS absolute_path, p.relative_path AS relative_path, "
            "p.depth AS depth",
            {"ps": path_str},
        )
        if not path_rows:
            path_rows = self._graph.execute(
                "MATCH (p:Path) WHERE p.path_str = $ps OR p.absolute_path = $ps "
                "OR p.relative_path = $ps "
                "RETURN p.id AS id, p.path_str AS path_str, p.path_hash AS path_hash, "
                "p.absolute_path AS absolute_path, p.relative_path AS relative_path, "
                "p.depth AS depth",
                {"ps": norm},
            )

        path_info = [dict(r) for r in path_rows] if path_rows else []

        # Find File/Folder via HAS_PATH relationships
        ff_rows = self._graph.execute(
            "MATCH (p:Path) WHERE p.path_str = $ps OR p.absolute_path = $ps "
            "OPTIONAL MATCH (f:File)-[:FILE_HAS_PATH]->(p) "
            "OPTIONAL MATCH (fo:Folder)-[:FOLDER_HAS_PATH]->(p) "
            "RETURN DISTINCT f.id AS file_id, f.name AS file_name, "
            "f.file_size AS file_size, f.extension AS extension, "
            "f.lifecycle_state AS file_ls, "
            "fo.id AS folder_id, fo.name AS folder_name, "
            "fo.is_entry_point AS is_entry_point, fo.lifecycle_state AS folder_ls",
            {"ps": path_str},
        )

        file_folder = [dict(r) for r in ff_rows] if ff_rows else []

        # Content nodes
        content = self._query_content({norm})

        # Taxonomy nodes
        taxo_candidates = {path_str, norm}
        taxo_candidates.discard("")
        taxo_results: list[dict[str, Any]] = []
        for c in taxo_candidates:
            rows = self._graph.execute(
                "MATCH (t:TaxonomyNode) WHERE t.source_file = $sp "
                "RETURN t.name AS name, t.node_type AS node_type, "
                "t.source_file AS source_file, t.id AS id",
                {"sp": c},
            )
            for r in rows:
                taxo_results.append({
                    "name": r.get("name", ""),
                    "node_type": r.get("node_type", ""),
                    "source_file": r.get("source_file", ""),
                    "id": r.get("id", ""),
                })

        return {
            "path": path_info,
            "file_folder": file_folder,
            "content": content,
            "taxonomy": taxo_results,
        }

    def discover_content_tables(self) -> list[str]:
        if self._content_tables is not None:
            return self._content_tables

        known_system = {
            "Path", "Folder", "File", "Layer", "TaxonomyNode",
            "NodeType", "DomainType", "RelationType", "Status",
        }
        result: list[str] = []
        try:
            rows = self._graph.execute("CALL show_tables() RETURN *")
            for row in rows:
                name = row.get("name") or row.get("table_name")
                if name is None:
                    vals = list(row.values())
                    if len(vals) >= 2:
                        name = vals[1]
                if not name or name in known_system:
                    continue
                try:
                    self._graph.execute(
                        f"MATCH (n:{name}) WHERE n.source_path IS NOT NULL "
                        "RETURN count(*) AS cnt LIMIT 1"
                    )
                    result.append(name)
                except RuntimeError:
                    pass
        except RuntimeError:
            pass
        self._content_tables = result
        return result

    # ── helpers ──

    def _collect_candidate_paths(self, source_file: str) -> set[str]:
        candidates: set[str] = {source_file, _normalize(source_file)}
        try:
            path_rows = self._graph.execute(
                "MATCH (p:Path) WHERE p.path_str = $sf OR p.absolute_path = $sf "
                "RETURN p.path_str AS ps, p.absolute_path AS ap",
                {"sf": source_file},
            )
            for r in path_rows:
                for val in (r.get("ps"), r.get("ap")):
                    if val:
                        candidates.add(val)
                        candidates.add(_normalize(val))
        except RuntimeError:
            pass
        candidates.discard("")
        return candidates

    def _query_content(
        self, candidates: set[str], taxon_name: str = "",
    ) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        for table in self.discover_content_tables():
            for c in candidates:
                try:
                    rows = self._graph.execute(
                        f"MATCH (c:{table}) WHERE c.source_path = $sp "
                        "RETURN c.id AS cid, c.text AS text, "
                        "c.artifact_type AS atype, c.source_path AS sp",
                        {"sp": c},
                    )
                    for r in rows:
                        results.append({
                            "taxonomy_name": taxon_name,
                            "path": c,
                            "content_id": r.get("cid"),
                            "content_text": r.get("text"),
                            "content_table": table,
                            "source_path": r.get("sp", ""),
                            "artifact_type": r.get("atype", ""),
                        })
                except RuntimeError:
                    continue
        return results
Wait, I just realized something. In my _query_content, I iterate over all candidate paths for each content table. This could produce duplicate results if multiple candidates match the same content node. I should deduplicate.

Let me add deduplication based on content_table + content_id.

Actually, for the use case, having a few duplicates isn't critical, but let me clean it up for correctness. I'll track seen (table, id) pairs.

Also, I should handle the case where _normalize returns "/" for empty paths. Let me make sure that works correctly.

Let me also check: does MATCH (n:{table}) WHERE n.source_path IS NOT NULL work with Kuzu? It should, since source_path is a column in the schema. If the column doesn't exist, Kuzu will raise an error, which we catch with the try/except.

Actually wait - if the column source_path doesn't exist on the table, MATCH (n:{table}) WHERE n.source_path IS NOT NULL would error. My try/except handles this by skipping the table. But this means that some tables that have source_path but are created by other pipelines might be missed. Looking at the codebase, all content tables created by graph_storage.py have source_path. This is fine.

Now, there's one subtle issue. In _collect_candidate_paths, I query Path matching source_file. But Path nodes store path_str as the raw absolute path from the OS (with backslashes on Windows). The TaxonomyNode.source_file also stores the raw path. So when I do:

"MATCH (p:Path) WHERE p.path_str = $sf OR p.absolute_path = $sf"
This should match because both sides store the same raw path string.

But there's a corner case: the TaxonomyNode might have been created by the taxonomy pipeline (not the path pipeline), and its source_file might not correspond to any Path node. In that case, _collect_candidate_paths will just return the raw and normalized versions of the source_file, which is fine.

OK, I think the implementation is solid. Let me create the files now.

Also, I need to add the adapters/queries/__init__.py to make it a package. I'll export BiDirectionalQuery from it.

Then I'll add the S15 test to the integration test file.

For the test, I need to think about what data will be in the graph after running PathPipeline, ContentPipeline, and TaxonomyPipeline. The test setup in S1-S7 creates:

Path, Folder, File nodes (from PathPipeline)
Readme content nodes (from ContentPipeline with label "readme")
TaxonomyNode nodes for Layer-A, Layer-B (from TaxonomyPipeline)
For the bi-directional test, I need to ensure there's a path-based connection between taxonomy and content. Layer-A and Layer-B don't have source_file set by default... Let me check the TaxonomyIngestionPipeline.

Looking at the taxonomy pipeline code, TaxonomyNode.source_file is set when the node is created by path_to_taxonomy (as legacy). For pure taxonomy nodes (Layer-A, Layer-B), the source_file is empty string by default.

For the test to work, I need taxonomy nodes that have a source_file that matches a content node's source_path. Let me design the test to:

Create a test directory with files
Run PathPipeline → creates Path, File, TaxonomyNode (legacy with source_file)
Run ContentPipeline → creates content with source_path
Now the legacy TaxonomyNode nodes have source_file that matches content.source_path (both point to the same files)
Run BiDirectionalQuery
Wait, but the legacy TaxonomyNode nodes are created with names like "Content:/path/to/file.py". Let me think about what the actual matching would look like.

From path_to_taxonomy.py:

def _to_legacy_taxonomy_node(self, artifact) -> TaxonomyNode:
    name_prefix = "Folder" if artifact.artifact_type == "folder_node" else "Content"
    path_str = artifact.path_string
    return TaxonomyNode(
        id=self._make_path_id(path_str),
        name=f"{name_prefix}:{path_str}",
        ...
        source_file=path_str,
        ...
    )
So legacy TaxonomyNode nodes have:

source_file = artifact.path_string (raw absolute path)
name = "Content:/path/to/file.py" or "Folder:/path/to/dir"
Content nodes (from content pipeline) have:

source_path = normalized path (lowercased, forward slashes)
So when I match:

content_for_taxonomy("legacy-taxonomy-id") → gets source_file = raw path → normalizes it → matches content.source_path
taxonomy_for_content(content_id, "readme") → gets source_path = normalized path → tries to match TaxonomyNode.source_file
The first direction should work because I normalize and match against the normalized content source_path.

The second direction might fail if TaxonomyNode.source_file is in raw format (with backslashes on Windows) and I'm only looking for the normalized format. But my code tries both {sp, _normalize(sp)} as candidates, and since sp is already normalized, _normalize(sp) == sp. So both candidates are the same.

Wait, the issue is:

Content.source_path = "c:/foo/bar.py" (already normalized)
TaxonomyNode.source_file = "C:\foo\bar.py" (raw)
My candidates are {"c:/foo/bar.py", "c:/foo/bar.py"} which are the same
So I only try "c:/foo/bar.py" against TaxonomyNode.source_file = "C:\foo\bar.py"
This won't match!
I need to handle this. Let me think...

Actually, wait. Looking at the code more carefully:

In content_for_taxonomy:

TaxonomyNode.source_file = "C:\foo\bar.py" (raw)
I normalize it to "c:/foo/bar.py"
I query content tables with "c:/foo/bar.py" as source_path
Content.source_path = "c:/foo/bar.py" (normalized)
This matches!
In taxonomy_for_content:

Content.source_path = "c:/foo/bar.py" (normalized)
I try to match against TaxonomyNode.source_file
TaxonomyNode.source_file = "C:\foo\bar.py" (raw, with backslashes different case)
Direct match fails because "c:/foo/bar.py" ≠ "C:\foo\bar.py"
I need to also try matching against a normalized version. But in Kuzu I can't use LOWER() safely.

What if I do the matching in Python? No, that's too slow.

Alternative: I could query ALL TaxonomyNode nodes, normalize their source_file in Python, and compare. But that's also slow for large graphs.

Better approach: normalize the path and also try the denormalized version. But I don't know the denormalized version.

Actually, the simplest fix: normalize the content.source_path and also try to match by reconstructing the likely raw path. For Windows, the raw path would have backslashes and preserve original case. But we don't know the original case.

Hmm, this is a fundamental issue with the normalization mismatch. Let me think about the best approach...

Option 1: Query with both source_file = $sp and then also query where LOWER(source_file) = $sp if available. But I was worried about LOWER() support.

Option 2: Match via Path node as bridge. Content.source_path normalized ≈ Path.path_str normalized (they should match). Then use Path to find TaxonomyNode.

Wait, but Path.path_str is raw. So normalize both and match:

content.source_path = "c:/foo/bar.py"
normalize(path.path_str) should equal "c:/foo/bar.py"
Then from Path, we find TaxonomyNode where source_file = path_str (both raw).

This would work! Let me implement this:

For taxonomy_for_content:

Get content.source_path (normalized)
Find Path where normalize(path_str) = content.source_path OR path_str directly matches
For each found Path, find TaxonomyNode where source_file = path.path_str
Let me update the implementation:

def taxonomy_for_content(self, content_id: int, content_table: str) -> list[dict[str, Any]]:
    content = self._graph.execute(
        f"MATCH (c:{content_table} {{id: $id}}) "
        "RETURN c.source_path AS source_path",
        {"id": content_id},
    )
    if not content:
        return []
    sp = (content[0].get("source_path", "") or "")
    if not sp:
        return []

    # Find matching Path nodes (bridge)
    path_rows = self._graph.execute(
        "MATCH (p:Path) WHERE p.path_str = $sp OR p.absolute_path = $sp "
        "RETURN p.path_str AS ps, p.absolute_path AS ap",
        {"sp": sp},
    )
    
    # Collect candidate source_file values for TaxonomyNode lookup
    candidates = {sp}
    for r in path_rows:
        for val in (r.get("ps"), r.get("ap")):
            if val:
                candidates.add(val)
    candidates.discard("")

    results = []
    for c in candidates:
        rows = self._graph.execute(
            "MATCH (t:TaxonomyNode) WHERE t.source_file = $sp "
            "RETURN t.name AS name, t.node_type AS node_type, "
            "t.source_file AS source_file, t.id AS id",
            {"sp": c},
        )
        for r in rows:
            results.append({...})
    return results
This should work! When content.source_path = "c:/foo/bar.py" (normalized):

Path might be stored with path_str = "C:\foo\bar.py" or "C:/foo/bar.py"
If Path.path_str = "C:\foo\bar.py", the direct match p.path_str = $sp with sp="c:/foo/bar.py" fails
But I also need to try normalizing...
Hmm, Path stores path_str = artifact.path_string which is the raw absolute path. On Windows, this would be C:\foo\bar.py. So matching p.path_str = "c:/foo/bar.py" would fail.

I need to normalize in the query. But LOWER() might not be available. Let me check...

Actually, let me just try the query with both the raw and normalized source_path for Path matching:

# Try direct match first (if Path stores path with forward slashes)
path_rows = self._graph.execute(
    "MATCH (p:Path) WHERE p.path_str = $sp OR p.absolute_path = $sp "
    "RETURN p.path_str AS ps, p.absolute_path AS ap",
    {"sp": sp},
)

# If no match, try via the normalized-to-raw bridge
if not path_rows:
    # Get all Path nodes and match in Python (only if small graph)
    # OR search by hash...
    pass
This is getting messy. Let me take a step back.

The fundamental issue is that content tables store paths in normalized form (lowercase, forward slashes) while Path and TaxonomyNode store paths in raw OS format.

A clean solution: When storing content, also store the non-normalized source_path. But that would mean changing the ingestion pipeline, which is out of scope.

Alternative clean solution: In my queries, I'll do the normalization in Python for both directions. For taxonomy_for_content:

Get content.source_path (normalized)
Also query the Path table where normalize(path_str) = content.source_path
But Kuzu might not support apply functions in WHERE
Actually, the cleanest solution that doesn't require LOWER() in Kuzu:

For taxonomy_for_content:

Get content.source_path (normalized)
Query: find any Path node where path_str (or absolute_path) when normalized matches
Since we can't do this in Kuzu without LOWER(), let's try an alternative:
Find Path nodes by checking if their path_hash matches... no, hash is different.
Wait, I just realized something. The content.source_path is the normalized version of the same path that goes into Path.path_str. Both originate from the same file path. So:

Original file path: C:\Project\src\main.py
Path.path_str: C:\Project\src\main.py (raw)
Content.source_path: c:/project/src/main.py (normalized)
These are the same path, just different formats. If I could do LOWER(REPLACE(p.path_str, '\\', '/')) in Kuzu, I could match. But I'm not sure if Kuzu supports this.

Let me just try a different approach: In taxonomy_for_content, I'll pass both the raw (if we can reconstruct it) and normalized forms. Actually, since I don't know the raw form, let me just try all possibilities:

Try exact match against TaxonomyNode.source_file
If no results, try to find via Path bridge:
Match content.source_path against normalized Path.path_str
We can't do this easily in Kuzu without string functions
OK let me think about this differently. What if I just always work with normalized paths in both directions?

For content_for_taxonomy:

Get TaxonomyNode.source_file (raw, e.g., C:\foo\bar.py)
Normalize to c:/foo/bar.py
Content.source_path is stored as c:/foo/bar.py (already normalized)
Match works!
For taxonomy_for_content:

Get content.source_path (normalized, e.g., c:/foo/bar.py)
Need to match against TaxonomyNode.source_file (raw, e.g., C:\foo\bar.py)
Match doesn't work directly!
For this case, I can query ALL TaxonomyNode nodes and filter in Python. This is only practical for small/medium graphs, but since this is a development tool, it should be fine.

Actually, for a more robust solution, I can query Path nodes and use them as the bridge:

# Find Path nodes via normalized match (approximate)
# Get all Path nodes that might match (we'll check memory)
Or better: I can do it in two steps:

Try to find a Path node that corresponds to the content's source_path
Use the Path node's path_str to find TaxonomyNode
For step 1, since Path.path_str is in raw format, I need to normalize it to match. But Kuzu doesn't have a normalize function...

One practical approach: look up the Path by exact match first (in case the source_path is stored in a matching format), then also try to find Path nodes by other means.

Actually, let me just handle this pragmatically:

Try exact match first
If that fails, query all TaxonomyNode nodes in memory and match via Python
def taxonomy_for_content(self, content_id: int, content_table: str) -> list[dict[str, Any]]:
    # Get content
    content = ...
    sp = ...
    
    # Try direct match
    results = self._graph.execute(
        "MATCH (t:TaxonomyNode) WHERE t.source_file = $sp ...",
        {"sp": sp},
    )
    if results:
        return [format(results)]
    
    # Try via Path bridge
    # Find all Path nodes, normalize their path_str in Python, match against sp
    all_paths = self._graph.execute(
        "MATCH (p:Path) RETURN p.path_str AS ps, p.absolute_path AS ap, p.path_hash AS ph"
    )
    matching_path_hash = None
    for p_row in all_paths:
        raw = p_row.get("ps") or p_row.get("ap") or ""
        if raw and _normalize(raw) == sp:
            matching_path_hash = p_row.get("ph")
            break
    
    if matching_path_hash:
        results = self._graph.execute(
            "MATCH (t:TaxonomyNode {path_hash: $ph}) RETURN ...",
            {"ph": matching_path_hash},
        )
        return [format(results)]
    
    return []
But wait, TaxonomyNode has path_hash in its schema! I can use that as the bridge!

Looking at TAXONOMY_NODE_SCHEMA:

TAXONOMY_NODE_SCHEMA: dict[str, str] = {
    "id": "STRING",
    "uuid": "STRING",
    ...
    "source_file": "STRING",
    ...
    "path_hash": "STRING",
    ...
}
And in _write_legacy_nodes:

safe_props = {
    ...
    "path_hash": path_hash,
    ...
}
Where path_hash comes from meta.get("path_hash", "") which is artifact.path_hash.

And Path node also has path_hash. Content nodes don't have path_hash.

So the path_hash bridge:

Path.path_hash = hash of the path
TaxonomyNode.path_hash = same hash (for legacy nodes from path pipeline)
File.path_hash = same hash
Folder.path_hash = same hash
But content nodes don't have path_hash. So for content→taxonomy, I need to:

Get content.source_path (normalized)
Find Path by matching normalized path_str
Get Path.path_hash
Find TaxonomyNode by path_hash
This is more reliable! Let me use this approach.

But finding Path by normalized path_str... I still need to normalize Path.path_str in Kuzu, which might not be possible without LOWER().

Alternative: hash the content source_path the same way as path_hash and match directly.

In path_to_taxonomy.py, path_hash is computed as:

# In the artifact itself, presumably:
artifact.path_hash = hashlib.sha256(normalized_path.encode()).hexdigest()
Let me check how path_hash is created. I need to find the PathScanner or wherever path_hash is computed.

Let me search for where path_hash is computed.

Let me look at the _hash method in path_scan.py to understand how path_hash is computed.

Now I understand the path_hash computation:

In path_scan.py:

@staticmethod
def _hash(path: str) -> str:
    normalized = path.replace("\\", "/").lower()
    return hashlib.sha256(normalized.encode()).hexdigest()
In cache_filter.py:

def _compute_path_hash(path: str) -> str:
    normalized = path.replace("\\", "/").lower()
    return hashlib.sha256(normalized.encode()).hexdigest()
So path_hash = sha256(path.replace("\\", "/").lower()).

And the _normalize function in graph_storage.py:

def _normalize(source_path: str) -> str:
    normalized = source_path.replace("\\", "/").rstrip("/")
    return normalized.lower() if normalized else "/"
So content stores source_path = normalize(path) = path lowercased with forward slashes, trailing / stripped.

Wait, content source_path is normalized by _normalize which strips trailing /, while path_hash is computed from the path without stripping trailing /. Let me re-check...

Actually, _hash in path_scan.py does .replace("\\", "/").lower() but does NOT strip trailing /. So for a root directory path like C:\foo\bar, the hash would be sha256("c:/foo/bar").

But _normalize (used for content source_path) strips trailing /. So for the same root path:

path_hash = sha256("c:/foo/bar")
content.source_path = "c:/foo/bar"
They're the same because the root path doesn't have a trailing /. But for a path like C:\foo\bar\:

path_hash = sha256("c:/foo/bar/") - includes trailing slash
content.source_path = "c:/foo/bar" - stripped
Wait, let me check what the actual path string would be. os.scandir returns paths without trailing slashes. And Path(root_dir).resolve() also doesn't add trailing slashes. So the paths should be clean.

But a root directory entry itself: str(Path(root_dir).resolve()) gives something like C:\project\test_entry without trailing slash. Good.

Content's source_path uses _normalize which strips trailing /. For file paths, there's no trailing slash anyway. For directory folders used as entry points for content... Well, content is only generated for files, not folders. So source_path for content should always be a file path without trailing slash.

So path_hash and _normalize(path) are essentially:

path_hash: replace("\", "/").lower() → hash
source_path: replace("\", "/").rstrip("/").lower()
For file paths without trailing slashes, both produce the same normalized string.

So path_hash can serve as a reliable bridge between Path and content:

Path has path_hash (computed from normalized path)
Content has source_path (also normalized)
content.source_path should equal the string that was hashed to get Path.path_hash
For a query bridge:

Content.source_path = "c:/foo/bar.py"
Path.path_hash = sha256("c:/foo/bar.py")
I can compute path_hash from source_path and match!
This is very useful for taxonomy_for_content:

Content.source_path = "c:/foo/bar.py"
Compute path_hash = sha256("c:/foo/bar.py".encode()).hexdigest()
Find Path by path_hash
Then TaxonomyNode by path_hash (legacy nodes) or by source_file = Path.path_str
But taxonomy nodes from the taxonomy pipeline (Layer-A, Layer-B, etc.) don't have source_file set or don't have path_hash set. So the bridge via path_hash only works for legacy taxonomy nodes (from the path pipeline).

For the test to be meaningful, I should focus on legacy TaxonomyNode nodes (from path_to_taxonomy), which DO have source_file and path_hash set.

OK, let me simplify my approach. For the bidirectional query, I'll:

Match on path strings directly (trying raw and normalized)
Also use path_hash as a bridge when available
Let me simplify the implementation:

For content_for_taxonomy:

Get TaxonomyNode by id
Get source_file and path_hash
Normalize source_file
Query content tables with normalized source_path
Also query by path_hash if available (find Path, then content by Path relationship)
For taxonomy_for_content:

Get content by id and table
Get source_path
Compute path_hash from source_path
Try to find TaxonomyNode by: a. source_file = source_path (exact) b. path_hash match (via computed hash) c. source_file matching in normalized form
For full_path_context:

Find Path by various path formats
Use Path to find File/Folder
Compute path_hash and find content
Find TaxonomyNode by source_file and path_hash
This is getting complex. Let me write a pragmatic implementation that handles the common cases well. The key insight is that content.source_path is always normalized (lowercase, forward slashes), while TaxonomyNode.source_file and Path.path_str are in their original OS format.

Let me finalize:

def _normalize(path: str) -> str:
    normalized = path.replace("\\", "/").rstrip("/")
    return normalized.lower() if normalized else "/"

def _compute_path_hash(path: str) -> str:
    normalized = path.replace("\\", "/").lower()
    return hashlib.sha256(normalized.encode()).hexdigest()
For content_for_taxonomy(self, taxonomy_node_id):

Get taxonomy node → source_file, path_hash, name
candidates = {source_file, _normalize(source_file)}
For each content table, match source_path against candidates
If no results, try via path_hash → Path → content
For taxonomy_for_content(self, content_id, content_table):

Get content → source_path
Compute path_hash from source_path
candidates = {source_path}
Try to find Path by path_hash, add Path.path_str to candidates
Try to find TaxonomyNode by source_file in candidates or by path_hash
Also try other potential matching approaches
For full_path_context(self, path_str):

Normalize path_str → norm
Try to find Path by path_str, absolute_path, relative_path
If not found, try with norm
Find File/Folder via HAS_PATH
Compute path_hash, find content by source_path
Find TaxonomyNode by source_file or path_hash
Let me write this now and stop overthinking.

Actually, you know what, let me just make a clean, practical implementation. The key operations:

Normalize path for content lookups
Try raw path for taxonomy lookups
Use path_hash as secondary match mechanism
Let me write the code now.

Now I have a complete picture. Key discovery:

path_hash = sha256(path.replace("\\", "/").lower()) (from path_scan.py:101-103)
Content source_path = path.replace("\\", "/").rstrip("/").lower() (from graph_storage.py:14-16)
These use the same normalization, so path_hash can be a computed bridge
Let me create the implementation:

$ New-Item -ItemType Directory -Path "D:\Agent_Skills\GitNexus\gitnexus\docs\File_System_Layered_Graph\adapters\queries" -Force


    Directory: D:\Agent_Skills\GitNexus\gitnexus\docs\File_System_Layered_Graph\adapters

Mode                 LastWriteTime         Length Name
----                 -------------         ------ ----
d----           5/22/2026  8:52 AM                queries

Now let me create the init.py and bidirectional.py files.

from adapters.queries.bidirectional import BiDirectionalQuery

__all__ = ["BiDirectionalQuery"]
Now create the main bidirectional.py file.

"""Bi-directional taxonomy<->content query interface using (:Path) node as bridge."""

from __future__ import annotations

import hashlib
from typing import Any

from adapters.interfaces import GraphDBAdapter


def _normalize_path(path: str) -> str:
    normalized = path.replace("\\", "/").rstrip("/")
    return normalized.lower() if normalized else "/"


def _compute_path_hash(path: str) -> str:
    normalized = path.replace("\\", "/").lower()
    return hashlib.sha256(normalized.encode()).hexdigest()


_KNOWN_SYSTEM = {
    "Path", "Folder", "File", "Layer", "TaxonomyNode",
    "NodeType", "DomainType", "RelationType", "Status",
}


class BiDirectionalQuery:
    """Query bridge between TaxonomyNode, Path, and dynamic content tables."""

    def __init__(self, graph: GraphDBAdapter) -> None:
        self._graph = graph
        self._content_tables: list[str] | None = None

    def content_for_taxonomy(self, taxonomy_node_id: str) -> list[dict[str, Any]]:
        """Return all content nodes linked to a taxonomy node via its source_file."""
        taxon = self._graph.execute(
            "MATCH (t:TaxonomyNode {id: $id}) "
            "RETURN t.source_file AS source_file, t.name AS name, "
            "t.path_hash AS path_hash, t.id AS id",
            {"id": taxonomy_node_id},
        )
        if not taxon:
            return []

        source_file = (taxon[0].get("source_file", "") or "")
        name = taxon[0].get("name", "") or ""
        path_hash = taxon[0].get("path_hash", "") or ""

        candidates: set[str] = set()
        if source_file:
            candidates.add(source_file)
            candidates.add(_normalize_path(source_file))

        if not candidates and path_hash:
            paths = self._graph.execute(
                "MATCH (p:Path {path_hash: $ph}) RETURN p.path_str AS ps, p.absolute_path AS ap",
                {"ph": path_hash},
            )
            for r in paths:
                for v in (r.get("ps"), r.get("ap")):
                    if v:
                        candidates.add(v)
                        candidates.add(_normalize_path(v))

        candidates.discard("")
        return self._query_content_from(candidates, taxon_name=name, path_hash=path_hash)

    def taxonomy_for_content(self, content_id: int, content_table: str) -> list[dict[str, Any]]:
        """Return TaxonomyNode(s) linked to a content node via source_path/path_hash."""
        content = self._graph.execute(
            f"MATCH (c:{content_table} {{id: $id}}) "
            "RETURN c.source_path AS source_path",
            {"id": content_id},
        )
        if not content:
            return []
        source_path = (content[0].get("source_path", "") or "")
        if not source_path:
            return []

        computed_hash = _compute_path_hash(source_path)

        candidates: set[str] = {source_path}

        path_rows = self._graph.execute(
            "MATCH (p:Path {path_hash: $ph}) RETURN p.path_str AS ps, p.absolute_path AS ap",
            {"ph": computed_hash},
        )
        for r in path_rows:
            for v in (r.get("ps"), r.get("ap")):
                if v:
                    candidates.add(v)

        seen: set[str] = set()
        results: list[dict[str, Any]] = []

        for c in candidates:
            rows = self._graph.execute(
                "MATCH (t:TaxonomyNode) WHERE t.source_file = $sp "
                "RETURN t.name AS name, t.node_type AS node_type, "
                "t.source_file AS source_file, t.id AS id",
                {"sp": c},
            )
            for r in rows:
                tid = r.get("id", "") or ""
                if tid and tid not in seen:
                    seen.add(tid)
                    results.append({
                        "name": r.get("name", "") or "",
                        "node_type": r.get("node_type", "") or "",
                        "source_file": r.get("source_file", "") or "",
                        "id": tid,
                    })

        if not results:
            rows = self._graph.execute(
                "MATCH (t:TaxonomyNode {path_hash: $ph}) "
                "RETURN t.name AS name, t.node_type AS node_type, "
                "t.source_file AS source_file, t.id AS id",
                {"ph": computed_hash},
            )
            for r in rows:
                tid = r.get("id", "") or ""
                if tid and tid not in seen:
                    seen.add(tid)
                    results.append({
                        "name": r.get("name", "") or "",
                        "node_type": r.get("node_type", "") or "",
                        "source_file": r.get("source_file", "") or "",
                        "id": tid,
                    })

        return results

    def full_path_context(self, path_str: str) -> dict[str, Any]:
        """Return Path, File/Folder, content, and taxonomy for a given path."""
        norm = _normalize_path(path_str)
        ph = _compute_path_hash(path_str)

        path_info = self._match_path_node(path_str, norm, ph)
        file_folder = self._match_file_folder(path_str)
        content = self._query_content_from({norm})
        taxonomy = self._match_taxonomy(path_str, norm, ph)

        return {
            "path": path_info,
            "file_folder": file_folder,
            "content": content,
            "taxonomy": taxonomy,
        }

    def discover_content_tables(self) -> list[str]:
        """Auto-discover content node tables via CALL show_tables()."""
        if self._content_tables is not None:
            return self._content_tables

        result: list[str] = []
        try:
            rows = self._graph.execute("CALL show_tables() RETURN *")
            for row in rows:
                name = row.get("name") or row.get("table_name")
                if name is None:
                    vals = list(row.values())
                    if len(vals) >= 2:
                        name = vals[1]
                if not name or name in _KNOWN_SYSTEM:
                    continue
                try:
                    self._graph.execute(
                        f"MATCH (n:{name}) WHERE n.source_path IS NOT NULL "
                        "RETURN count(*) AS cnt LIMIT 1"
                    )
                    result.append(name)
                except RuntimeError:
                    pass
        except RuntimeError:
            pass
        self._content_tables = result
        return result

    # ── internal helpers ──────────────────────────────────────

    def _query_content_from(
        self, candidates: set[str], taxon_name: str = "", path_hash: str = "",
    ) -> list[dict[str, Any]]:
        """Iterate content tables, collect nodes whose source_path matches."""
        results: list[dict[str, Any]] = []
        seen: set[tuple[str, int]] = set()

        for table in self.discover_content_tables():
            for c in candidates:
                try:
                    rows = self._graph.execute(
                        f"MATCH (c:{table}) WHERE c.source_path = $sp "
                        "RETURN c.id AS cid, c.text AS text, "
                        "c.artifact_type AS atype, c.source_path AS sp",
                        {"sp": c},
                    )
                    for r in rows:
                        cid = r.get("cid")
                        if cid is None:
                            continue
                        key = (table, int(cid))
                        if key in seen:
                            continue
                        seen.add(key)
                        results.append({
                            "taxonomy_name": taxon_name,
                            "path": c,
                            "content_id": cid,
                            "content_text": r.get("text"),
                            "content_table": table,
                            "source_path": r.get("sp", "") or "",
                            "artifact_type": r.get("atype") or "",
                        })
                except RuntimeError:
                    continue

        if not results and path_hash:
            for table in self.discover_content_tables():
                try:
                    path_rows = self._graph.execute(
                        "MATCH (p:Path {path_hash: $ph}) "
                        "OPTIONAL MATCH (f:File)-[:FILE_HAS_PATH]->(p) "
                        "RETURN p.path_str AS ps",
                        {"ph": path_hash},
                    )
                    for pr in path_rows:
                        ps = pr.get("ps") or ""
                        if ps:
                            inner = self._graph.execute(
                                f"MATCH (c:{table}) WHERE c.source_path = $sp "
                                "RETURN c.id AS cid, c.text AS text, "
                                "c.artifact_type AS atype, c.source_path AS sp",
                                {"sp": _normalize_path(ps)},
                            )
                            for r in inner:
                                cid = r.get("cid")
                                if cid is None:
                                    continue
                                key = (table, int(cid))
                                if key in seen:
                                    continue
                                seen.add(key)
                                results.append({
                                    "taxonomy_name": taxon_name,
                                    "path": ps,
                                    "content_id": cid,
                                    "content_text": r.get("text"),
                                    "content_table": table,
                                    "source_path": r.get("sp", "") or "",
                                    "artifact_type": r.get("atype") or "",
                                })
                except RuntimeError:
                    continue

        return results

    def _match_path_node(self, raw: str, norm: str, ph: str) -> list[dict[str, Any]]:
        """Find a Path node matching the given path string."""
        for ps in (raw, norm):
            rows = self._graph.execute(
                "MATCH (p:Path) WHERE p.path_str = $ps OR p.absolute_path = $ps "
                "OR p.relative_path = $ps "
                "RETURN p.id AS id, p.path_str AS path_str, p.path_hash AS path_hash, "
                "p.absolute_path AS absolute_path, p.relative_path AS relative_path, "
                "p.depth AS depth",
                {"ps": ps},
            )
            if rows:
                return [dict(r) for r in rows]

        if ph:
            rows = self._graph.execute(
                "MATCH (p:Path {path_hash: $ph}) "
                "RETURN p.id AS id, p.path_str AS path_str, p.path_hash AS path_hash, "
                "p.absolute_path AS absolute_path, p.relative_path AS relative_path, "
                "p.depth AS depth",
                {"ph": ph},
            )
            if rows:
                return [dict(r) for r in rows]
        return []

    def _match_file_folder(self, path_str: str) -> list[dict[str, Any]]:
        """Find File/Folder nodes linked to Path via HAS_PATH."""
        rows = self._graph.execute(
            "MATCH (p:Path) WHERE p.path_str = $ps OR p.absolute_path = $ps "
            "OPTIONAL MATCH (f:File)-[:FILE_HAS_PATH]->(p) "
            "OPTIONAL MATCH (fo:Folder)-[:FOLDER_HAS_PATH]->(p) "
            "RETURN DISTINCT f.id AS file_id, f.name AS file_name, "
            "f.file_size AS file_size, f.extension AS extension, "
            "f.lifecycle_state AS file_ls, "
            "fo.id AS folder_id, fo.name AS folder_name, "
            "fo.is_entry_point AS is_entry_point, fo.lifecycle_state AS folder_ls",
            {"ps": path_str},
        )
        return [dict(r) for r in rows] if rows else []

    def _match_taxonomy(self, raw: str, norm: str, ph: str) -> list[dict[str, Any]]:
        """Find TaxonomyNode matching path string or path_hash."""
        seen: set[str] = set()
        results: list[dict[str, Any]] = []

        for candidate in {raw, norm}:
            rows = self._graph.execute(
                "MATCH (t:TaxonomyNode) WHERE t.source_file = $sp "
                "RETURN t.name AS name, t.node_type AS node_type, "
                "t.source_file AS source_file, t.id AS id",
                {"sp": candidate},
            )
            for r in rows:
                tid = r.get("id", "") or ""
                if tid and tid not in seen:
                    seen.add(tid)
                    results.append({
                        "name": r.get("name", "") or "",
                        "node_type": r.get("node_type", "") or "",
                        "source_file": r.get("source_file", "") or "",
                        "id": tid,
                    })

        if ph:
            rows = self._graph.execute(
                "MATCH (t:TaxonomyNode {path_hash: $ph}) "
                "RETURN t.name AS name, t.node_type AS node_type, "
                "t.source_file AS source_file, t.id AS id",
                {"ph": ph},
            )
            for r in rows:
                tid = r.get("id", "") or ""
                if tid and tid not in seen:
                    seen.add(tid)
                    results.append({
                        "name": r.get("name", "") or "",
                        "node_type": r.get("node_type", "") or "",
                        "source_file": r.get("source_file", "") or "",
                        "id": tid,
                    })

        return results
Now I need to add the S15 test to the integration test file. Let me design the test carefully.

The integration test already runs:

S1-S4: PathPipeline on a test directory with files: src/main.py, src/utils.py, docs/readme.md, data/config.json (plus folders: test_entry, src, docs, data)
S5: ContentPipeline on docs/readme.md → creates readme table
S6-S7: TaxonomyPipeline creates Layer-A, Layer-B
After S7, the graph has:

Path nodes for all 8 entries
Folder nodes for 4 folders
File nodes for 4 files
TaxonomyNode nodes: 2 from taxonomy pipeline (Layer-A, Layer-B with no source_file) + 8 legacy from path pipeline (with source_file)
Content nodes in readme table
For S15, I need:

A legacy TaxonomyNode that has source_file matching a content node's source_path
The readme content table has entries for docs/readme.md
Let me check what the readme content source_path would be. Looking at S5:

content_path = os.path.join(ENTRY, "docs", "readme.md")
...
pipe_content.run([{
    "id": item_id,
    "text": content_text,
    "label": "readme",
    "path": content_path,
    ...
}])
In graph_storage.py, source_path is stored as _normalize(item.get("path", "")) where _normalize converts to lowercase forward-slash.

So content.source_path = _normalize("C:\...\test_entry\docs\readme.md") = "c:/.../test_entry/docs/readme.md" (lowercase).

And legacy TaxonomyNode for docs/readme.md has:

source_file = artifact.path_string from scan = "C:\...\test_entry\docs\readme.md" (raw, with backslashes)
name = "Content:C:...\test_entry\docs\readme.md"
path_hash = computed from normalized path
So for the test:

Find a legacy TaxonomyNode whose source_file contains "readme.md"
Call content_for_taxonomy(taxonomy_id) → should find content from readme table
Find a content node from readme table
Call taxonomy_for_content(content_id, "readme") → should find legacy taxonomy node
Let me also need to check if the readme content table is still available after S7 (taxonomy recreate). Looking at S7, it doesn't drop content tables - it only recreates TaxonomyNode, NodeType, etc. And the check in S7 verifies that Path, Folder, File survive. So readme table should still be there.

Wait, actually looking at S7 more carefully:

pipe_taxo = TaxonomyIngestionPipeline(
    ...
    mode="recreate",
    ...
)
And in the taxonomy pipeline, recreate mode drops taxonomy-related tables (TaxonomyNode, NodeType, DomainType, etc.). It should NOT drop content tables.

Let me check the taxonomy pipeline to confirm:

Let me check how the taxonomy recreate mode works to ensure content tables survive:

Let me check the TaxonomyIngestionPipeline itself to understand what happens in "recreate" mode.

Let me check what _TaxonomyGraphStorageStage does in "recreate" mode - does it drop all tables or just taxonomy tables?

Now I understand the taxonomy recreate mode. It drops ONLY the tables listed in DROP_ORDER:

"creates", "contains", "owned_by", "groups", "uses", "serializes", "persists", "caches", "invalidates", "triggers", "flows_to", "registers", "implements", "depends_on", "composes", "inherits" (relationship tables)
"has_status", "has_domain", "has_node_type" (classification relationship tables)
"Status", "RelationType", "DomainType", "NodeType" (enum tables)
"TaxonomyNode" (the main node table)
So after taxonomy recreate, the following tables survive:

Path, Folder, File, Layer (from path pipeline)
Any content tables (readme, prose, code, etc.)
FOLDER_HAS_PATH, FILE_HAS_PATH, LAYER_HAS_PATH (relationship tables)
But TaxonomyNode is dropped and recreated! So the legacy taxonomy nodes from the path pipeline are lost. Wait, but S7 checks that legacy TaxonomyNode nodes still exist:

check("S7: TaxonomyNode count in Kuzu >= 2", t7 >= 2)
And S8 checks:

check("S8: TaxonomyNode table has both architecture and path nodes",
      t8_taxo_count >= 10)  # 2 from taxonomy + 8 from path
Hmm, but S8 uses a FRESH in-memory graph (graph2), not the same graph. So S7 doesn't verify that legacy taxonomy nodes survive taxonomy recreate. It just says t7 >= 2, which are the Layer-A and Layer-B nodes.

Looking at S7 more carefully - it creates Layer-A and Layer-B in the taxonomy pipeline with source_file NOT set (empty string by default). After taxonomy recreate, there are 2 TaxonomyNode nodes (Layer-A, Layer-B) and legacy nodes are gone.

But then S15 needs legacy TaxonomyNode nodes to test the bridge! The legacies were created in S1 but then potentially dropped by S7 taxonomy recreate.

Wait, but S1 and S3 run PathPipeline which creates legacy TaxonomyNode nodes. Then S7 runs TaxonomyPipeline in recreate mode which drops TaxonomyNode table and recreates it with only Layer-A and Layer-B. So after S7, there are no legacy TaxonomyNode nodes.

So for S15, I need to run PathPipeline again (after S7) to create fresh legacy TaxonomyNode nodes. OR I could run S15 right after S5 (before S7 taxonomy pipeline), but that would be fragile.

Actually, looking at S8, it uses a separate graph. And S10 also uses a separate graph. So the pattern is that we can create a fresh graph for testing.

But wait, the original task says to test:

Run PathPipeline + TaxonomyPipeline + ContentPipeline on test directory
Call bidirectional queries
Since S7 recreates the TaxonomyNode table (dropping legacy nodes), I need to either: a) Run PathPipeline AFTER S7 to recreate legacy nodes b) Create a fresh graph for S15

Option (a) is cleaner since it uses the existing graph setup from S1-S7. Let me check: does running PathPipeline after taxonomy recreate work? Yes, S8 already tests this: taxonomy recreate → PathPipeline → path legacy nodes coexist.

So for S15, I can:

Re-run PathPipeline on ENTRY (to create legacy TaxonomyNode nodes)
Re-run ContentPipeline on ENTRY content (to create content nodes with matching source_path)
Run the bidirectional queries
But wait, S5 already ran content on docs/readme.md and created a readme table. If the readme table still exists after S7 (it should, since taxonomy only drops taxonomy-related tables), then the content is still there.

Let me think about what tables exist after S7:

Path, Folder, File, Layer (from S1/S3 path pipelines)
readme content table (from S5 content pipeline)
TaxonomyNode, NodeType, DomainType, RelationType, Status (from S7 taxonomy recreate)
After re-running PathPipeline:

Legacy TaxonomyNode nodes are added back
So content.source_path for readme table entries should match the legacy TaxonomyNode.source_file for docs/readme.md.

Wait, but S5 uses item_id which is computed as:

item_id = int(hashlib.sha256(content_path.encode()).hexdigest(), 16) % (2**63 - 1)
And S5 only creates entries in the readme table. If I re-run content pipeline on the same content, it would update existing nodes (since the id matches by hash).

Actually, for the test, I just need:

After S7, verify the readme table exists with content
Re-run PathPipeline (or just ensure legacy TaxonomyNode for readme.md exists)
Run bidirectional queries
Let me simplify: I'll create a fresh graph for S15 to avoid depending on the state after S7. This is the pattern used in S10, S13, S14.

Wait, but the test already uses graph (the main one). After S7, graph still has:

Path, Folder, File nodes
readme content table
2 TaxonomyNode nodes (Layer-A, Layer-B)
If I want to test with legacy TaxonomyNode nodes, I need to run PathPipeline again. But the Readme.md content was from S5 - let me check if the readme content still exists...

Actually, the readme content table is a Kuzu table. It was created in S5 and survives all subsequent operations (nothing drops it). So the content is still there.

And the file docs/readme.md still exists on disk (it wasn't deleted in any scenario).

So for S15, I can:

Re-run PathPipeline on ENTRY → creates legacy TaxonomyNode for docs/readme.md
Run bidirectional queries using the legacy taxonomy node
But wait, the content pipeline in S5 uses a path like:

content_path = os.path.join(ENTRY, "docs", "readme.md")
And item_id = hashlib.sha256(content_path.encode()). This creates a content node in the readme table with:

id = hash of content_path
source_path = _normalize(content_path) = normalized version
text = content of readme.md
Then the legacy TaxonomyNode from PathPipeline has:

source_file = raw path ENTRY/docs/readme.md (with backslashes on Windows)
path_hash = sha256(normalized path)
name = "Content:ENTRY/docs/readme.md"
So the bridge should work:

content_for_taxonomy: taxonomy.source_file → normalize → match content.source_path ✓
taxonomy_for_content: content.source_path → compute path_hash → find Path → find TaxonomyNode by Path.path_str ✓
Wait, for taxonomy_for_content, my current implementation does:

Get content.source_path (= normalized)
Compute path_hash from source_path
Find Path by path_hash → get path_str
Find TaxonomyNode by source_file = path_str
But actually, I also try direct source_file matching first. Let me trace through:

taxonomy_for_content(content_id, "readme"):

Get content.source_path = normalized path (e.g., "c:/test_entry/docs/readme.md")
Compute path_hash from normalized path
candidates = {source_path} = {"c:/test_entry/docs/readme.md"}
Find Path by path_hash → get Path with path_str = raw path ("C:\test_entry\docs\readme.md")
candidates = {"c:/test_entry/docs/readme.md", "C:\test_entry\docs\readme.md"}
Try each candidate against TaxonomyNode.source_file
"c:/test_entry/docs/readme.md" → no match (TaxonomyNode.source_file uses backslashes)
"C:\test_entry\docs\readme.md" → match!
So this should work.

Similarly for content_for_taxonomy(taxonomy_id):

Get TaxonomyNode.source_file = "C:\test_entry\docs\readme.md" (raw)
Normalize → "c:/test_entry/docs/readme.md"
candidates = {raw, normalized}
Query content table with normalized = "c:/test_entry/docs/readme.md" → match!
Great.

Now let me write the S15 test.

Actually, I realize I should also verify: what's the taxonomy node id for the legacy path nodes? Looking at _make_path_id:

def _make_path_id(path_string: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_DNS, f"path:{path_string}")
And _to_legacy_taxonomy_node:

return TaxonomyNode(
    id=self._make_path_id(path_str),  # Uses path_string
    name=f"{name_prefix}:{path_str}",
    source_file=path_str,
    ...
)
So the taxonomy node ID is deterministic: uuid5("path:"). I can look it up by querying the name pattern.

OK let me write the test now. Actually, let me also think about what would be a clean test flow:

S15: BI-DIRECTIONAL QUERY

Run PathPipeline on ENTRY (re-create legacy taxonomy nodes if needed)
Verify there's at least one legacy TaxonomyNode with source_file set
Verify content exists in readme table
Call content_for_taxonomy on a legacy taxonomy node → verify content found
Call taxonomy_for_content on a content node → verify taxonomy node found
Call full_path_context → verify all categories populated
Test edge cases: non-existent IDs → empty results, no crash
Let me write it.

Actually, I also need to ensure the readme content table still exists after S7. Looking at DROP_ORDER in taxonomy_graph_storage.py, it only drops taxonomy-related tables. The readme table should survive.

But wait, I should also check: did the content pipeline in S5 use source_path? Yes:

# S5:
pipe_content = IngestionPipeline(...)
r5 = pipe_content.run([{
    "id": item_id,
    "text": content_text,
    "label": "readme",
    "path": content_path,
    "content": content_text,
}])
In graph_storage.py, the items path stores:

source_path_norm = _normalize(item.get("path", ""))
...
self._graph.insert_node(table, {
    ...
    "source_path": source_path_norm,
    ...
})
So yes, content nodes in the readme table have source_path set to normalized path.

And the readme table was created in S5 and not dropped in S7. So after S7, the graph has:

readme table with content for docs/readme.md
2 TaxonomyNode nodes (Layer-A, Layer-B, no source_file)
Path, Folder, File tables for all test entries
Wait, but S7 dropped the TaxonomyNode table and recreated it. So the readme content exists, and Path nodes exist, but legacy TaxonomyNode nodes are gone.

For S15, I re-run PathPipeline which will:

Find existing Path, Folder, File nodes (skip or update them)
Create legacy TaxonomyNode nodes for all paths
This should work. Let me write the test.

For robustness, I'll test on a FRESH graph (separate from the main test), similar to S10, S13, S14.

Actually, looking at the test more carefully, after S7 the test continues with S8 using a FRESH graph2, S9 uses the main graph, S10 uses fresh graph10, etc. So the main graph has gone through S1-S7 but then is used for S9 as well.

For S15, since I need both content AND legacy taxonomy nodes, I have two options: a) Re-run PathPipeline on the existing graph to recreate legacy taxonomy nodes, then test b) Create a fresh graph and run all three pipelines

Option (a) is simpler and doesn't require creating new test data. But it depends on the existing test's ENTRY directory still being intact. Let me check: S10 creates and deletes cascade_test.md and keeper.md files, and S13/S14 create their own test dirs. The original ENTRY files (main.py, utils.py, readme.md, config.json) should still exist.

Wait, S3 deletes utils.py! And S4 renames main.py to entry.py. So the ENTRY directory after all scenarios has:

src/entry.py (was main.py, renamed)
docs/readme.md (should still exist)
data/config.json (should still exist)
plus any leftover files from S10/S13/S14
So readme.md should be available for testing.

Let me design S15 to:

Re-run PathPipeline on ENTRY to create fresh legacy taxonomy nodes
Find a legacy taxonomy node for readme.md
Find content in readme table
Test bidirectional queries
Let me also think about what to import. From adapters.queries.bidirectional, I need BiDirectionalQuery.

Now let me write the S15 test code. Let me also double-check my bidirectional.py code for any issues.

Actually, I realize there's one issue: in _query_content_from, I'm using int(cid) to deduplicate. But content IDs in some tables might be INT64 (from graph_storage.py) or potentially other types. Let me handle this more gracefully:

key = (table, cid)  # just use whatever type it is
if key in seen:
    continue
seen.add(key)
Actually, hashable types would work fine. INT64 is hashable. Let me just use key = (table, cid) without int conversion. But Kuzu might return INT64 as Python int or numpy int64. Both are hashable.

Let me leave it as int(cid) for now since the IDs from graph_storage.py are always INT64 (computed from hashlib modulo 2^63-1).

OK, let me write the test and finalize everything.

Now I understand the full picture. Let me add the S15 scenario to the integration test:

I need to insert the S15 test before the final results/cleanup section. Let me add it between the end of S14 and the results printout.

Now let me run the tests to verify everything works. Let me first do a quick dry-run to check for syntax errors, then run the full test suite.

Let me first check for any issues by running just the import and quick syntax check.

Now let me run the tests to verify everything passes:

$ cd "D:\Agent_Skills\GitNexus\gitnexus\docs\File_System_Layered_Graph" && python test_p22_integration.py 2>&1

Skipping stage 'taxonomy_load': Loader failed on purpose
Skipping stage 'crash_stage': Intentional crash for SKIP test
Test entry   : C:\Users\Ahmed\AppData\Local\Temp\p22__n47u_ie\test_entry
Kuzu         : in-memory

========================================================================
S1: INITIAL SCAN
========================================================================
  [PASS] S1.path_count == 8
    metrics: created=16, updated=0
  [PASS] S1: Path nodes = 8
  [PASS] S1: Folder nodes = 4
  [PASS] S1: File nodes = 4
  [PASS] S1: TaxonomyNode legacy = 8
  [PASS] S1: is_entry_point on root
  [PASS] S1: FOLDER_HAS_PATH edges
  [PASS] S1: FILE_HAS_PATH edges
  [PASS] S1: main.py File node exists
  [PASS] S1: main.py extension = .py
  [PASS] S1: main.py file_size > 0
  [PASS] S1: cache seeded with paths
  [PASS] S1: cache has path-type entries
  [PASS] S1: cache has folder-type entries
  [PASS] S1: cache has file-type entries
  [PASS] S1: cache lifecycle_state active

========================================================================
S2: INCREMENTAL RE-SCAN
========================================================================
  [PASS] S2: no new nodes (created=0)
  [PASS] S2: existing nodes updated
  [PASS] S2: Path count unchanged

========================================================================
S3: FILE ADDED + DELETED
========================================================================
  [PASS] S3: new_module.py File node exists
  [PASS] S3: utils.py still exists in Kuzu (deleted on disk, not in DB)
  [PASS] S3: utils.py lifecycle_state = deleted
  [PASS] S3: new_module.py lifecycle_state = created
  [PASS] S3: Path count = 8 (add 1, delete 1, but delete is disk-only)

========================================================================
S4: RENAME DETECTION
========================================================================
  [PASS] S4: handle_rename returned UUID (cache mapped)
  [PASS] S4: entry.py File node exists in Kuzu
  [PASS] S4: entry.py lifecycle_state set
  [PASS] S4: old path removed from cache by_path
  [PASS] S4: new path in cache by_path
  [PASS] S4: at least one entry marked renamed

========================================================================
S5: CONTENT PIPELINE
========================================================================
  [PASS] S5: items_processed == 1
  [PASS] S5: nodes_created >= 0
  [PASS] S5: vector index has entries
  [PASS] S5: `readme` content table populated

========================================================================
S6: ERROR HANDLING
========================================================================
  [PASS] S6a: invalid path raises ValueError/OSError
  [PASS] S6b: empty dir returns path_count >= 1
  [PASS] S6b: empty dir creates Path node(s)
  [PASS] S6c: permission error handled gracefully

========================================================================
S7: TAXONOMY PIPELINE
========================================================================
  [PASS] S7: taxonomy nodes created
  [PASS] S7: taxonomy edges created
  [PASS] S7: enum tables populated
  [PASS] S7: vector index populated
  [PASS] S7: TaxonomyNode count in Kuzu >= 2
  [PASS] S7: Path table survives recreate
  [PASS] S7: Folder table survives recreate
  [PASS] S7: File table survives recreate
  [PASS] S7: lifecycle states present on TaxonomyNode

========================================================================
S8: TAXONOMY RECREATE -> PATH PIPELINE
========================================================================
  [PASS] S8: taxonomy nodes created first
  [PASS] S8: taxonomy edges created first
  [PASS] S8: path pipeline runs after taxonomy recreate (no binder exception)
  [PASS] S8: TaxonomyNode table has both architecture and path nodes
  [PASS] S8: Path table intact after taxonomy->path order
  [PASS] S8: TaxonomyNode has node_type column for path legacy nodes
  [PASS] S8: TaxonomyNode has depth column
  [PASS] S8: architecture nodes have lifecycle_state

========================================================================
S9: ERROR RECOVERY
========================================================================

  S9a: Permission-denied subfolder skip
  [PASS] S9a: scan completes despite permission-denied subfolder

  S9b: RecoveryConfig skip on Kuzu write failure
  [PASS] S9b: path pipeline with recovery config runs

  S9c: Retry on transient failure
  [PASS] S9c: retry config pipeline runs normally

  S9d: ABORT on critical failure
  [PASS] S9d: invalid path with abort raises exception

  S9e: SKIP_STAGE on loader failure
  [PASS] S9e: SKIP_STAGE on taxonomy_load allows pipeline to complete (fallback)

  S9f: Recovery API contract
  [PASS] S9f: RecoveryAction has RETRY
  [PASS] S9f: RecoveryAction has SKIP
  [PASS] S9f: RecoveryAction has ABORT
  [PASS] S9f: RecoveryAction has SKIP_STAGE
  [PASS] S9f: RetryConfig stores max_retries
  [PASS] S9f: RetryConfig stores base_delay
  [PASS] S9f: RecoveryConfig.for_stage returns per-stage config or defaults

  S9g: pipeline_errors collected in payload
  [PASS] S9g: no pipeline_errors in successful run

  S9h: SKIP action handled in catch-all
  [PASS] S9h: SKIP action allows pipeline to continue
  [PASS] S9h: pipeline_errors recorded for SKIP action
  [PASS] S9h: error record has stage name
  [PASS] S9h: error record has action=skip
  [PASS] S9h: error record has exception detail

  S9i: Retry backoff logging
  [PASS] S9i: retry succeeded - pipeline completes
  [PASS] S9i: flipflop stage executed successfully
  [PASS] S9i: retry log message present (Retry 1/3)
  [PASS] S9i: retry configuration produces correct delays

========================================================================
S10: FILE DELETION -> CONTENT CASCADE
========================================================================
  [PASS] S10a: PathPipeline creates File nodes for both .md files
  [PASS] S10b: vector index has content from both files
  [PASS] S10b: cascade_test.md content has source_path
  [PASS] S10b: keeper.md content has source_path
  [PASS] S10b: cascade_test content is active before deletion
  [PASS] S10b: keeper content is active before deletion
  [PASS] S10b: content in FAISS before deletion
  [PASS] S10c: cascade_test.md File lifecycle_state = deleted
  [PASS] S10c: keeper.md File still active
  [PASS] S10c: cascade_test Content lifecycle_state = deleted after cascade
  [PASS] S10c: keeper Content unchanged (active)
  [PASS] S10c: vector index size decreased after cascade
  [PASS] S10c: content cascade reports removed IDs

========================================================================
S11: QUERY CACHE ISOLATION BY MODEL
========================================================================
  [PASS] S11: query cached under e5-small is retrievable
  [PASS] S11: same query key returns None after model change to e5-large
  [PASS] S11: query cached under e5-large is retrievable
  [PASS] S11: e5-small cache isolated from separate e5-large manager
  [PASS] S11: re-created e5-small entry is retrievable after switching back
  [PASS] S11: empty model_name uses raw key (no prefix)
  [PASS] S11: stats includes model_name field

========================================================================
S12: PYTHONPARSER AST STRATEGIES
========================================================================
  [PASS] S12: module docstring extracted
  [PASS] S12: class docstring extracted (Animal)
  [PASS] S12: function docstring extracted (speak)
  [PASS] S12: stdlib import categorized correctly
  [PASS] S12: third-party import categorized correctly
  [PASS] S12: local import categorized correctly
  [PASS] S12: Animal class extracted
  [PASS] S12: Dog class extracted
  [PASS] S12: Animal has bases
  [PASS] S12: Animal has methods
  [PASS] S12: Animal has create method
  [PASS] S12: Animal has docstring in metadata
  [PASS] S12: Dog inherits Animal
  [PASS] S12: no standalone functions in source (all are methods)
  [PASS] S12: no docstrings when DocstringStrategy excluded
  [PASS] S12: no functions when FunctionStrategy excluded
  [PASS] S12: imports present with custom strategies
  [PASS] S12: classes present with custom strategies
  [PASS] S12: AssignmentStrategy extracts CONSTANT_VALUE
  [PASS] S12 Pattern: TODO extracted
  [PASS] S12 Pattern: FIXME extracted
  [PASS] S12 Pattern: todo kind tracked
  [PASS] S12 Pattern: __all__ magic extracted
  [PASS] S12 Pattern: __version__ magic extracted
  [PASS] S12 Pattern: logger.info extracted
  [PASS] S12 Pattern: logger.error extracted
  [PASS] S12 Pattern: type comment extracted
  [PASS] S12 Symbol: module scope extracted
  [PASS] S12 Symbol: class scope extracted (Outer)
  [PASS] S12 Symbol: function scope extracted (method)
  [PASS] S12 Symbol: nested function scope (nested)
  [PASS] S12 Symbol: module scope type correct
  [PASS] S12 Symbol: class scope type correct
  [PASS] S12 Symbol: MODULE_VAR in module symbols
  [PASS] S12 Symbol: inner_var is_local
  [PASS] S12 CF: call graph for entry_point
  [PASS] S12 CF: entry_point calls helper_a
  [PASS] S12 CF: entry_point calls helper_b
  [PASS] S12 CF: Base class inheritance extracted
  [PASS] S12 CF: Derived inherits from Base
  [PASS] S12 CF: exception handling extracted
  [PASS] S12 CF: try has finally
  [PASS] S12 CF: try has 2 handlers
  [PASS] S12 CF: first handler catches ValueError
  [PASS] S12 CF: second handler catches TypeError
  [PASS] S12 CF: decorator on entry_point
  [PASS] S12 CF: some_decorator in decorator list
  [PASS] S12 Edge: PatternStrategy empty file
  [PASS] S12 Edge: SymbolStrategy empty file (module scope only)
  [PASS] S12 Edge: ControlFlowStrategy empty file
  [PASS] S12 Edge: PatternStrategy no matches
  [PASS] S12 Edge: SymbolStrategy has module scope even with no matches
  [PASS] S12 Edge: ControlFlowStrategy no matches

========================================================================
S13: RENAME -> FLUSH TO KUZU
========================================================================
  [PASS] S13a: PathPipeline creates nodes
  [PASS] S13a: File node for alpha.py exists
  [PASS] S13a: File node for helper.py exists
  [PASS] S13a: Folder node for lib exists
  [PASS] S13b: handle_rename file returns UUID
  [PASS] S13c: handle_rename dir returns UUID
  [PASS] S13d: cascade_rename finds lib/helper.py child
  [PASS] S13e: at least 3 renamed entries (beta + mylib + helper)
  [PASS] S13f: Kuzu still has old path_str for alpha.py before flush
  [PASS] S13f: Kuzu still has old path_str for lib dir before flush
  [PASS] S13g: Kuzu does NOT have new path_str for beta.py before flush
  [PASS] S13g: Kuzu does NOT have new path_str for mylib dir before flush
  [PASS] S13h: flush_renames returns >= 3
  [PASS] S13i: Path node beta.py exists
  [PASS] S13i: beta.py path_str updated
  [PASS] S13i: beta.py absolute_path updated
  [PASS] S13i: beta.py path_hash non-empty
  [PASS] S13i: Path node mylib exists
  [PASS] S13i: mylib path_str updated
  [PASS] S13i: mylib absolute_path updated
  [PASS] S13i: mylib path_hash non-empty
  [PASS] S13j: File alpha.py path_hash updated
  [PASS] S13j: File alpha.py lifecycle_state = renamed
  [PASS] S13k: Folder lib path_hash updated
  [PASS] S13k: Folder lib lifecycle_state = renamed
  [PASS] S13l: old path_str for alpha.py returns 0
  [PASS] S13l: old path_str for lib dir returns 0
  [PASS] S13m: cache entry beta.py path_hash updated
  [PASS] S13m: cache entry mylib path_hash updated
  [PASS] S13n: second pipeline run completes
  [PASS] S13o: beta.py File node exists after pipeline
  [PASS] S13p: mylib Folder node exists after pipeline

========================================================================
S14: CHECKPOINT NODECACHESTORE PERSISTENCE
========================================================================
  [PASS] S14a: cache populated with nodes
  [PASS] S14b: cache has nodes after refresh
  [PASS] S14c: lifecycle_state set to modified
  [PASS] S14d: checkpoint saved
  [PASS] S14e: fresh cache starts empty
  [PASS] S14f: nodes loaded into fresh cache
  [PASS] S14g: modified lifecycle_state preserved
  [PASS] S14h: by_path index populated
  [PASS] S14i: by_type index populated
  [PASS] S14j: metadata store populated after load
  [PASS] S14k: load from non-existent checkpoint does not crash
========================================================================
S15: BI-DIRECTIONAL QUERY
========================================================================
  [PASS] S15a: PathPipeline creates path nodes
  [PASS] S15b: ContentPipeline creates readme content
  [PASS] S15b: readme table has entries
  [PASS] S15c: Taxonomy pipeline creates nodes
  [PASS] S15d: Path pipeline legacy nodes recreated
  [PASS] S15e: legacy taxonomy nodes with source_file exist
  [PASS] S15f: legacy taxonomy node for readme.md found
  [FAIL] S15g: content_for_taxonomy returns results
  [PASS] S15h: readme content node exists
  [PASS] S15i: taxonomy_for_content returns results
  [PASS] S15i: taxo_result has name
  [PASS] S15i: taxo_result has source_file
  [PASS] S15i: taxo_result has node_type
  [PASS] S15j: full_path_context has path info
  [PASS] S15j: full_path_context has file_folder
  [FAIL] S15j: full_path_context has content
  [PASS] S15j: full_path_context has taxonomy
  [PASS] S15k: content_for_taxonomy with bad id returns []
  [PASS] S15l: taxonomy_for_content with bad id returns []
  [PASS] S15m: full_path_context with bad path returns empty categories
  [PASS] S15n: discover_content_tables includes readme
  [PASS] S15o: content_for_taxonomy with empty id

========================================================================
RESULTS: 213 passed, 2 failed  *** SOME TESTS FAILED ***
========================================================================
Two tests failed:

S15g: content_for_taxonomy returns results - content_for_taxonomy is returning empty for a valid taxonomy node
S15j: full_path_context has content - content not found in full_path_context
But S15i: taxonomy_for_content returns results passed! So the taxonomy→content direction works but content→taxonomy direction doesn't?

Wait, let me re-read the directions:

content_for_taxonomy: taxonomy → content (FAIL)
taxonomy_for_content: content → taxonomy (PASS)
That's odd. Let me debug.

The issue might be path normalization. Let me check what's happening:

For content_for_taxonomy:

Get TaxonomyNode with id=tid → source_file = raw path with backslashes
Normalize → forward slashes, lowercase
Query content tables with this normalized path
But content tables store source_path... let me check
Wait, the readme content table was created in S15b. Let me trace through:

In graph_storage.py, content items path:

source_path_norm = _normalize(item.get("path", ""))
Where item.get("path") = content_md15 = os.path.join(ENTRY, "docs", "readme.md") which on Windows would be something like C:\Users\Ahmed\AppData\Local\Temp\p22__n47u_ie\test_entry\docs\readme.md.

And _normalize converts to lowercase forward-slash.

The taxonomy node's source_file would be the raw path from artifact.path_string, which is the same as os.path.join(ENTRY, "docs", "readme.md").

So when I normalize taxonomy.source_file in content_for_taxonomy, it should match content.source_path.

Let me debug by adding some print statements to see what's happening. Actually, let me first check the CONTAINS query result to see the actual taxonomy node data.

Actually, looking at the test code:

t15_rows = graph15.execute(
    "MATCH (t:TaxonomyNode) WHERE t.source_file CONTAINS 'readme' "
    "RETURN t.id AS tid, t.name AS tname, t.source_file AS sf",
)
This should find a legacy taxonomy node. The question is whether content_for_taxonomy(tid) can find matching content.

Let me think about what could go wrong:

The taxonomy node's source_file is in raw format
_normalize_path(source_file) produces the normalized form
Content's source_path is the normalized form
They should match!
Unless... the _normalize_path function doesn't match the _normalize from graph_storage.py.

Let me compare:

graph_storage.py _normalize:
normalized = source_path.replace("\\", "/").rstrip("/")
return normalized.lower() if normalized else "/"
My _normalize_path:
normalized = path.replace("\\", "/").rstrip("/")
return normalized.lower() if normalized else "/"
They're identical. So the normalization should produce the same result.

Wait, maybe the issue is that the content's source_path isn't matching because it's stored differently. Let me check the actual values.

Let me add some debug output and re-run. But first, let me also check: does the readme table actually have a source_path column? In the content pipeline, when creating the table:

if table not in self._tables:
    schema = {
        "id": "INT64",
        "text": "STRING",
        "label": "STRING",
        "embedding": f"FLOAT[{self._dimension}]",
        "lifecycle_state": "STRING",
        "source_path": "STRING",
    }
    self._graph.create_node_table(table, schema, "id")
So yes, source_path is part of the schema when the table is created.

Hmm wait, but what if the readme table already exists? The content pipeline is smart about re-using existing tables. Let me trace through S15b:

In graph_storage.py:

table = item["label"]  # = "readme"
if table not in self._tables:  # first time, so True
    self._tables.add(table)
    # create table
else:
    # alter table
The _tables set is local to the unit instance. Since this is a fresh graph15, the readme table doesn't exist yet. So it creates a new table with source_path column. Good.

So why is the query failing?

Let me add debug code to check. Actually, let me just print the values.

Wait, let me check another possibility: the content table query uses source_path column. Let me verify what the actual column names are in Kuzu. When creating:

"source_path": "STRING",
In Kuzu's CREATE NODE TABLE:

fields = ", ".join(f"{col} {typ}" for col, typ in schema.items())
sql = f"CREATE NODE TABLE {table} ({fields}, PRIMARY KEY ({pk}))"
So the column name is source_path. Good.

But when I query:

f"MATCH (c:{table}) WHERE c.source_path = $sp "
This should work.

Wait, I just realized something: In my test, I pass content_md15 to full_path_context:

ctx = bq.full_path_context(content_md15)
And content_md15 = os.path.join(ENTRY, "docs", "readme.md") which is the raw path with backslashes.

In full_path_context, I normalize to norm and compute ph. Then:

content = self._query_content_from({norm})
This should work because norm is the normalized path.

Hmm, let me look more carefully at _query_content_from:

def _query_content_from(
    self, candidates: set[str], taxon_name: str = "", path_hash: str = "",
) -> list[dict[str, Any]]:
    ...
    for table in self.discover_content_tables():
        for c in candidates:
            try:
                rows = self._graph.execute(
                    f"MATCH (c:{table}) WHERE c.source_path = $sp "
                    "RETURN c.id AS cid, c.text AS text, "
                    "c.artifact_type AS atype, c.source_path AS sp",
                    {"sp": c},
                )
Wait - discover_content_tables() is called without arguments as self.discover_content_tables() - that's fine, it's a method.

But wait, there's an issue! Looking at _query_content_from - in the full_path_context case:

content = self._query_content_from({norm})
And norm = _normalize_path(path_str) where path_str = content_md15.

So _normalize_path produces the normalized path.

And content nodes store source_path = _normalize(item.get("path", "")).

Both should produce the same normalized path. Unless there's a difference in trailing slash or something.

Actually, I wonder: os.path.join(ENTRY, "docs", "readme.md") produces a path like C:\Users\...\test_entry\docs\readme.md. After normalization with _normalize_path, this becomes c:/users/.../test_entry/docs/readme.md.

And in the content pipeline:

source_path_norm = _normalize(item.get("path", ""))
Where item.get("path") = content_md15 = os.path.join(ENTRY, "docs", "readme.md").

After normalization, this is also c:/users/.../test_entry/docs/readme.md.

These should match!

Let me add debug to see what's happening. Let me also check if _normalize_path('') returns "/" instead of "", causing issues.

Actually, I wonder if the issue is more subtle. Let me check: is my _normalize_path function being imported correctly? In the bidirectional.py module:

def _normalize_path(path: str) -> str:
    normalized = path.replace("\\", "/").rstrip("/")
    return normalized.lower() if normalized else "/"
Note: if normalized else "/" — this means if normalized is empty after stripping "/", it returns "/". But a file path like c:/users/.../readme.md wouldn't be empty, so this shouldn't be an issue.

Wait, actually there's a subtle bug: if normalized checks if the string is truthy. An empty string is falsy. But what if the path is /? Then normalized = "/".rstrip("/") = "", which is falsy, so it returns "/". Good, that's correct.

Let me just add some debug prints to the test to figure out the issue.

Actually, hold on. Let me re-read the test output more carefully:

  [PASS] S15f: legacy taxonomy node for readme.md found
  [FAIL] S15g: content_for_taxonomy returns results
So a taxonomy node with source_file containing 'readme' was found, but content_for_taxonomy returns empty.

Let me think about another possibility: maybe discover_content_tables() doesn't include readme because the source_path IS NOT NULL check fails? No, the content was just created with source_path set.

Wait, there's a timing issue. discover_content_tables() caches its result. Let me check when it's first called:

In _query_content_from, self.discover_content_tables() is called. The first time, it scans the tables and caches. But if this is called after the content is created, it should find readme.

Actually... let me look at the test order more carefully:

# Step 2: ContentPipeline creates readme content
pipe_content15.run(...)

# Step 3: TaxonomyPipeline in recreate mode
pipe_taxo15.run(tg15)
# This drops and recreates TaxonomyNode, which drops nothing else

# Step 4: Re-run PathPipeline
PathPipeline(graph15).run(...)

# Step 5: content_for_taxonomy
bq = BiDirectionalQuery(graph15)
bq.content_for_taxonomy(tid)
When bq is instantiated, _content_tables is None. The first call to discover_content_tables() will scan show_tables() and find readme (created in step 2, not dropped by step 3).

OK, this should work. Let me just run a quick debug to see the actual values.

Actually, let me just check if the content source_path is different from what we're querying with. Let me add debug to the test.

Hmm, wait. Actually, maybe the issue is that content_md15 has backslashes (Windows), and when I normalize with _normalize_path, it correctly converts to forward slashes and lowercases. But what if the content pipeline stored a different format?

Let me check: item.get("path") = content_md15. In S15b:

content_md15 = os.path.join(ENTRY, "docs", "readme.md")
On Windows, this would be backslashes.

Then _normalize(content_md15) would convert to forward slashes and lowercase.

So content.source_path should be the normalized form.

And in _query_content_from({norm}), norm should be the same normalized form.

This should work... Let me just add a debug print.

Actually wait, I just realized something. In _query_content_from, I'm calling self.discover_content_tables() which fills the _content_tables cache. But what if another call to _query_content_from happened earlier when no content tables existed? Let me trace through full_path_context:

def full_path_context(self, path_str: str) -> dict[str, Any]:
    norm = _normalize_path(path_str)
    ph = _compute_path_hash(path_str)
    path_info = self._match_path_node(path_str, norm, ph)
    file_folder = self._match_file_folder(path_str)
    content = self._query_content_from({norm})    # <-- first call to discover_content_tables
    taxonomy = self._match_taxonomy(path_str, norm, ph)
    ...
This calls _query_content_from which calls self.discover_content_tables(). This should work because _content_tables is None and will be populated.

OK, let me just add debug output to the test to see what's happening.

Let me add a few debug queries and temporarily change a test to print results instead of checking.

Actually, I'll write a quick debugging script that runs the relevant parts.

Two tests failed. Let me debug the content → taxonomy direction:

$ cd "D:\Agent_Skills\GitNexus\gitnexus\docs\File_System_Layered_Graph" && python -c "
import sys, os, hashlib, tempfile, shutil
from pathlib import Path
sys.path.insert(0, '.')
from adapters.graph import KuzuGraphAdapter
from adapters.pipelines.path import PathPipeline
from adapters.pipelines.content import IngestionPipeline
from adapters.cache._manager import CacheManager, CacheConfig
from adapters.vector_index import FaissVectorIndexAdapter
from adapters.queries.bidirectional import BiDirectionalQuery, _normalize_path, _compute_path_hash
import numpy as np

class ZeroEmbedder:
    dimension = 384
    model_name = 'zero-stub'
    def embed(self, texts):
        return np.zeros((len(texts), 384), dtype=np.float32)
    def embed_query(self, text):
        return np.zeros(384, dtype=np.float32)

TMP = tempfile.mkdtemp(prefix='debug_')
ENTRY = os.path.join(TMP, 'test_entry')
os.makedirs(os.path.join(ENTRY, 'docs'))
Path(os.path.join(ENTRY, 'docs', 'readme.md')).write_text('# Test\n\nContent.\n')

graph = KuzuGraphAdapter(':memory:')
cm = CacheManager(graph=graph, config=CacheConfig(node_cache_seed_on_init=False))
embedder = ZeroEmbedder()
vindex = FaissVectorIndexAdapter(dimension=384)

# PathPipeline
PathPipeline(graph, cache_manager=cm).run({'entry_point_path': ENTRY})

# ContentPipeline
content_md = os.path.join(ENTRY, 'docs', 'readme.md')
text = Path(content_md).read_text()
cid = int(hashlib.sha256(content_md.encode()).hexdigest(), 16) % (2**63-1)
IngestionPipeline(embedder=embedder, graph=graph, vector_index=vindex, cache_manager=None).run([{
    'id': cid, 'text': text, 'label': 'readme', 'path': content_md, 'content': text
}])

# Show taxonomy node
t_rows = graph.execute(\"MATCH (t:TaxonomyNode) WHERE t.source_file CONTAINS 'readme' RETURN t.id AS tid, t.name AS tname, t.source_file AS sf\")
print('Taxonomy rows:', t_rows)
if t_rows:
    t = t_rows[0]
    tid = t['tid']
    sf = t['sf']
    print(f'  id={tid}')
    print(f'  source_file={sf!r}')
    print(f'  _normalize_path(sf)={_normalize_path(sf)!r}')
    print(f'  _compute_path_hash(sf)={_compute_path_hash(sf)}')

# Show content table
tables = graph.execute('CALL show_tables() RETURN *')
print('Tables:')
for r in tables:
    print(f'  {r}')
content_rows = graph.execute('MATCH (n:readme) RETURN n.id AS cid, n.source_path AS sp, n.text AS text')
print('Content rows:')
for r in content_rows:
    print(f'  cid={r[\"cid\"]} sp={r[\"sp\"]!r}')

# Now test content_for_taxonomy
bq = BiDirectionalQuery(graph)
if t_rows:
    results = bq.content_for_taxonomy(tid)
    print(f'content_for_taxonomy results: {len(results)}')
    for r in results:
        print(f'  {r}')

# Test full_path_context
ctx = bq.full_path_context(content_md)
print(f'full_path_context content count: {len(ctx[\"content\"])}')
for c in ctx['content']:
    print(f'  {c}')
print(f'Content path for comparison: {content_md!r}')
print(f'Normalized: {_normalize_path(content_md)!r}')

graph.close()
shutil.rmtree(TMP)
" 2>&1

t:TaxonomyNode: 
Line |
  43 |  t_rows = graph.execute(\"MATCH (t:TaxonomyNode) WHERE t.source_file C .
     |                                  ~~~~~~~~~~~~~~
     | The term 't:TaxonomyNode' is not recognized as a name of a cmdlet, function, script file, or executable program.
Check the spelling of the name, or if a path was included, verify that the path is correct and try again.
Ah, the issue is that PowerShell is interpreting the colon in t:TaxonomyNode as a drive letter separator. I need to escape colons for the inline script. Let me use a different quoting approach — write a temporary Python script file instead.

"""Debug bidirectional query path matching."""
import sys
import os
import hashlib
import tempfile
from pathlib import Path

sys.path.insert(0, r"D:\Agent_Skills\GitNexus\gitnexus\docs\File_System_Layered_Graph")

from adapters.graph import KuzuGraphAdapter
from adapters.pipelines.path import PathPipeline
from adapters.pipelines.content import IngestionPipeline
from adapters.cache._manager import CacheManager, CacheConfig
from adapters.vector_index import FaissVectorIndexAdapter
from adapters.queries.bidirectional import BiDirectionalQuery, _normalize_path, _compute_path_hash
import numpy as np


class ZeroEmbedder:
    dimension = 384
    model_name = "zero-stub"

    def embed(self, texts):
        return np.zeros((len(texts), 384), dtype=np.float32)

    def embed_query(self, text):
        return np.zeros(384, dtype=np.float32)


TMP = tempfile.mkdtemp(prefix="debug_")
ENTRY = os.path.join(TMP, "test_entry")
os.makedirs(os.path.join(ENTRY, "docs"))
Path(os.path.join(ENTRY, "docs", "readme.md")).write_text("# Test\n\nContent.\n")

graph = KuzuGraphAdapter(":memory:")
cm = CacheManager(graph=graph, config=CacheConfig(node_cache_seed_on_init=False))
embedder = ZeroEmbedder()
vindex = FaissVectorIndexAdapter(dimension=384)

# PathPipeline
PathPipeline(graph, cache_manager=cm).run({"entry_point_path": ENTRY})

# ContentPipeline
content_md = os.path.join(ENTRY, "docs", "readme.md")
text = Path(content_md).read_text()
cid = int(hashlib.sha256(content_md.encode()).hexdigest(), 16) % (2**63 - 1)
IngestionPipeline(
    embedder=embedder, graph=graph, vector_index=vindex, cache_manager=None
).run([
    {
        "id": cid,
        "text": text,
        "label": "readme",
        "path": content_md,
        "content": text,
    }
])

# Debug: show taxonomy nodes with source_file containing 'readme'
t_rows = graph.execute(
    "MATCH (t:TaxonomyNode) WHERE t.source_file CONTAINS 'readme' "
    "RETURN t.id AS tid, t.name AS tname, t.source_file AS sf"
)
print("Taxonomy rows:", t_rows)
if t_rows:
    t = t_rows[0]
    tid = t["tid"]
    sf = t["sf"]
    print(f"  id={tid}")
    print(f"  source_file={sf!r}")
    print(f"  _normalize_path(sf)={_normalize_path(sf)!r}")
    print(f"  _compute_path_hash(sf)={_compute_path_hash(sf)}")

# Show content table
content_rows = graph.execute(
    "MATCH (n:readme) RETURN n.id AS cid, n.source_path AS sp, n.text AS text"
)
print("Content rows:")
for r in content_rows:
    print(f"  cid={r['cid']} sp={r['sp']!r}")

# Test content_for_taxonomy
bq = BiDirectionalQuery(graph)
if t_rows:
    results = bq.content_for_taxonomy(tid)
    print(f"content_for_taxonomy results: {len(results)}")
    for r in results:
        print(f"  {r}")

# Test full_path_context
ctx = bq.full_path_context(content_md)
print(f"full_path_context content count: {len(ctx['content'])}")
for c in ctx["content"]:
    print(f"  {c}")
print(f"Content path: {content_md!r}")
print(f"Normalized: {_normalize_path(content_md)!r}")

# Direct query: does content match normalized path?
norm = _normalize_path(content_md)
direct = graph.execute(
    "MATCH (n:readme) WHERE n.source_path = $sp RETURN n.id AS cid, n.source_path AS sp",
    {"sp": norm},
)
print(f"Direct content query with norm: {direct}")

# Try different path variations
for variant in [content_md, content_md.replace("\\", "/"), content_md.lower(), content_md.replace("\\", "/").lower()]:
    vnorm = _normalize_path(variant)
    res = graph.execute("MATCH (n:readme) WHERE n.source_path = $sp RETURN count(*) AS cnt", {"sp": vnorm})
    print(f"  variant {variant!r} -> norm {vnorm!r} -> count={res[0]['cnt']}")

graph.close()

import shutil
shutil.rmtree(TMP)
$ python "C:\Users\Ahmed\AppData\Local\Temp\opencode\debug_bidi.py"

Taxonomy rows: [{'tid': 'f737c191-54c1-517a-bfd5-885eadecf300', 'tname': 'Content:C:\\Users\\Ahmed\\AppData\\Local\\Temp\\debug_brjsowra\\test_entry\\docs\\readme.md', 'sf': 'C:\\Users\\Ahmed\\AppData\\Local\\Temp\\debug_brjsowra\\test_entry\\docs\\readme.md'}]
  id=f737c191-54c1-517a-bfd5-885eadecf300
  source_file='C:\\Users\\Ahmed\\AppData\\Local\\Temp\\debug_brjsowra\\test_entry\\docs\\readme.md'
  _normalize_path(sf)='c:/users/ahmed/appdata/local/temp/debug_brjsowra/test_entry/docs/readme.md'
  _compute_path_hash(sf)=b55614bc190cb3f3854346c3066361f09cab65ac33efb674febb73ab014e2e82
Content rows:
  cid=3272560308280153699 sp='c:/users/ahmed/appdata/local/temp/debug_brjsowra/test_entry/docs/readme.md'
content_for_taxonomy results: 0
full_path_context content count: 0
Content path: 'C:\\Users\\Ahmed\\AppData\\Local\\Temp\\debug_brjsowra\\test_entry\\docs\\readme.md'
Normalized: 'c:/users/ahmed/appdata/local/temp/debug_brjsowra/test_entry/docs/readme.md'
Direct content query with norm: [{'cid': 3272560308280153699, 'sp': 'c:/users/ahmed/appdata/local/temp/debug_brjsowra/test_entry/docs/readme.md'}]
  variant 'C:\\Users\\Ahmed\\AppData\\Local\\Temp\\debug_brjsowra\\test_entry\\docs\\readme.md' -> norm 'c:/users/ahmed/appdata/local/temp/debug_brjsowra/test_entry/docs/readme.md' -> count=1
  variant 'C:/Users/Ahmed/AppData/Local/Temp/debug_brjsowra/test_entry/docs/readme.md' -> norm 'c:/users/ahmed/appdata/local/temp/debug_brjsowra/test_entry/docs/readme.md' -> count=1
  variant 'c:\\users\\ahmed\\appdata\\local\\temp\\debug_brjsowra\\test_entry\\docs\\readme.md' -> norm 'c:/users/ahmed/appdata/local/temp/debug_brjsowra/test_entry/docs/readme.md' -> count=1
  variant 'c:/users/ahmed/appdata/local/temp/debug_brjsowra/test_entry/docs/readme.md' -> norm 'c:/users/ahmed/appdata/local/temp/debug_brjsowra/test_entry/docs/readme.md' -> count=1
Interesting! The direct query with the normalized path works fine:

Direct content query with norm: [{'cid': 3272560308280153699, 'sp': 'c:/users/ahmed/appdata/local/temp/debug_brjsowra/test_entry/docs/readme.md'}]
But content_for_taxonomy returns 0 results. The issue must be in the discover_content_tables() method. Let me check if readme is being discovered.

Wait, looking more carefully at the output:

The content_for_taxonomy returned 0, but the direct query works
The full_path_context also returned 0 content
Let me check if discover_content_tables() is returning readme. Let me add a debug to the script.

Actually wait - looking at the code, discover_content_tables() checks WHERE n.source_path IS NOT NULL. Maybe for some reason the readme table doesn't trigger this properly? Let me check.

Actually, looking at it again - the direct query confirms the content exists with the correct normalized path. The issue must be in discover_content_tables() not detecting the readme table.

Let me add a debug to check what discover_content_tables() returns.

Wait actually, I just realized something. The _query_content_from method calls self.discover_content_tables(), but the issue might be that the content tables cache was populated BEFORE the content was created. Let me check.

No, in the debug script, bq is created after the content pipeline runs. So _content_tables should be None and will be populated on first call.

Let me check discover_content_tables() specifically.

The normalized paths match, so the issue is likely in discover_content_tables(). Let me debug further:

$ python -c "
import sys
sys.path.insert(0, r'D:\Agent_Skills\GitNexus\gitnexus\docs\File_System_Layered_Graph')
from adapters.graph import KuzuGraphAdapter

graph = KuzuGraphAdapter(':memory:')
# List all tables on empty DB
rows = graph.execute('CALL show_tables() RETURN *')
print('Tables on empty DB:')
for r in rows:
    print(f'  {r!r}')
    print(f'  keys={list(r.keys())}')
    print(f'  values={list(r.values())}')

# Create a table with source_path
graph.create_node_table('test_content', {'id': 'INT64', 'source_path': 'STRING'}, 'id')
graph.insert_node('test_content', {'id': 1, 'source_path': '/some/path'})

rows2 = graph.execute('CALL show_tables() RETURN *')
print()
print('Tables after creating test_content:')
for r in rows2:
    print(f'  {r!r}')

# Try the filter query
try:
    res = graph.execute(\"MATCH (n:test_content) WHERE n.source_path IS NOT NULL RETURN count(*) AS cnt LIMIT 1\")
    print(f'Filter query succeeded: {res}')
except Exception as e:
    print(f'Filter query failed: {e}')

# Try without LIMIT
try:
    res = graph.execute(\"MATCH (n:test_content) WHERE n.source_path IS NOT NULL RETURN count(*) AS cnt\")
    print(f'Filter query (no LIMIT): {res}')
except Exception as e:
    print(f'Filter query (no LIMIT) failed: {e}')
" 2>&1

n:test_content: 
Line |
  27 |      res = graph.execute(\"MATCH (n:test_content) WHERE n.source_path  .
     |                                   ~~~~~~~~~~~~~~
     | The term 'n:test_content' is not recognized as a name of a cmdlet, function, script file, or executable program.
Check the spelling of the name, or if a path was included, verify that the path is correct and try again.
The issue is the colon in n:test_content being misinterpreted by PowerShell as a drive letter. I need to write a Python script file and run it.

"""Debug discover_content_tables."""
import sys
sys.path.insert(0, r"D:\Agent_Skills\GitNexus\gitnexus\docs\File_System_Layered_Graph")

from adapters.graph import KuzuGraphAdapter

graph = KuzuGraphAdapter(":memory:")

# List all tables on empty DB
rows = graph.execute("CALL show_tables() RETURN *")
print("Tables on empty DB:")
for r in rows:
    print(f"  {r!r}")
    print(f"  keys={list(r.keys())}")
    print(f"  values={list(r.values())}")

# Create a table with source_path
graph.create_node_table("test_content", {"id": "INT64", "source_path": "STRING"}, "id")
graph.insert_node("test_content", {"id": 1, "source_path": "/some/path"})

rows2 = graph.execute("CALL show_tables() RETURN *")
print()
print("Tables after creating test_content:")
for r in rows2:
    print(f"  {r!r}")

# Try the filter query
try:
    res = graph.execute(
        "MATCH (n:test_content) WHERE n.source_path IS NOT NULL RETURN count(*) AS cnt LIMIT 1"
    )
    print(f"Filter query succeeded: {res}")
except Exception as e:
    print(f"Filter query failed: {e}")

# Try without LIMIT
try:
    res = graph.execute(
        "MATCH (n:test_content) WHERE n.source_path IS NOT NULL RETURN count(*) AS cnt"
    )
    print(f"Filter query (no LIMIT): {res}")
except Exception as e:
    print(f"Filter query (no LIMIT) failed: {e}")

# Now test with the real bidi query
import tempfile, os, hashlib
from pathlib import Path
import numpy as np

from adapters.pipelines.path import PathPipeline
from adapters.pipelines.content import IngestionPipeline
from adapters.cache._manager import CacheManager, CacheConfig
from adapters.vector_index import FaissVectorIndexAdapter
from adapters.queries.bidirectional import BiDirectionalQuery, _normalize_path

class ZeroEmbedder:
    dimension = 384
    model_name = "zero-stub"
    def embed(self, texts):
        return np.zeros((len(texts), 384), dtype=np.float32)
    def embed_query(self, text):
        return np.zeros(384, dtype=np.float32)

TMP = tempfile.mkdtemp(prefix="debug2_")
ENTRY = os.path.join(TMP, "test_entry")
os.makedirs(os.path.join(ENTRY, "docs"))
Path(os.path.join(ENTRY, "docs", "readme.md")).write_text("# Test\n\nContent.\n")

graph2 = KuzuGraphAdapter(":memory:")
cm = CacheManager(graph=graph2, config=CacheConfig(node_cache_seed_on_init=False))
embedder = ZeroEmbedder()
vindex = FaissVectorIndexAdapter(dimension=384)

PathPipeline(graph2, cache_manager=cm).run({"entry_point_path": ENTRY})

content_md = os.path.join(ENTRY, "docs", "readme.md")
text = Path(content_md).read_text()
cid = int(hashlib.sha256(content_md.encode()).hexdigest(), 16) % (2**63 - 1)
IngestionPipeline(
    embedder=embedder, graph=graph2, vector_index=vindex, cache_manager=None
).run([
    {"id": cid, "text": text, "label": "readme", "path": content_md, "content": text}
])

bq = BiDirectionalQuery(graph2)

# Debug discover_content_tables
print("\n=== discover_content_tables ===")
tables = bq.discover_content_tables()
print(f"Discovered tables: {tables}")

# Check if readme is there
if "readme" not in tables:
    print("readme NOT found! Checking show_tables directly...")
    rows = graph2.execute("CALL show_tables() RETURN *")
    for r in rows:
        print(f"  {r}")
    
    # Check if readme has source_path
    try:
        col_check = graph2.execute("MATCH (n:readme) WHERE n.source_path IS NOT NULL RETURN count(*) AS cnt")
        print(f"readme source_path check: {col_check}")
    except Exception as e:
        print(f"readme source_path check failed: {e}")
    
    # Show readme schema
    try:
        schema = graph2.execute("CALL show_tables() RETURN *")
        for r in schema:
            name = r.get("name") or (list(r.values())[1] if isinstance(r, dict) else r)
            if name == "readme":
                print(f"readme table info: {r}")
    except Exception as e:
        print(f"readme schema check failed: {e}")

import shutil
shutil.rmtree(TMP)