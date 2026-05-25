# Taxonomy Graph Storage — Design Spec

## Scope

This spec covers Stage 3 of `TaxonomyIngestionPipeline`: `TaxonomyGraphStorageStage` and its 5 sequential processing units.

## Table Listing

The stage manages 24 Kuzu tables:

| Category | Count | Tables |
|----------|-------|--------|
| Main node | 1 | `TaxonomyNode` |
| Enum node | 4 | `NodeType`, `DomainType`, `RelationType`, `Status` |
| Classif rel | 3 | `has_node_type`, `has_domain`, `has_status` |
| Edge rel | 16 | One per `RelationType` value (all `TaxonomyNode` → `TaxonomyNode`) |

## Complete Kuzu DDL

```sql
-- Main node table
CREATE NODE TABLE TaxonomyNode (
    id INT64,
    uuid STRING,
    name STRING,
    description STRING,
    source_file STRING,
    embedding FLOAT[384],
    PRIMARY KEY (id)
);

-- Enum lookup tables
CREATE NODE TABLE NodeType     (id INT64, name STRING, PRIMARY KEY (id));
CREATE NODE TABLE DomainType   (id INT64, name STRING, PRIMARY KEY (id));
CREATE NODE TABLE RelationType (id INT64, name STRING, PRIMARY KEY (id));
CREATE NODE TABLE Status       (id INT64, name STRING, PRIMARY KEY (id));

-- Classification relationship tables
CREATE REL TABLE has_node_type (FROM TaxonomyNode TO NodeType);
CREATE REL TABLE has_domain    (FROM TaxonomyNode TO DomainType);
CREATE REL TABLE has_status    (FROM TaxonomyNode TO Status);

-- Edge relationship tables (16 total, all TaxonomyNode → TaxonomyNode with label)
CREATE REL TABLE inherits      (FROM TaxonomyNode TO TaxonomyNode, label STRING);
CREATE REL TABLE composes      (FROM TaxonomyNode TO TaxonomyNode, label STRING);
CREATE REL TABLE depends_on    (FROM TaxonomyNode TO TaxonomyNode, label STRING);
CREATE REL TABLE implements    (FROM TaxonomyNode TO TaxonomyNode, label STRING);
CREATE REL TABLE registers     (FROM TaxonomyNode TO TaxonomyNode, label STRING);
CREATE REL TABLE flows_to      (FROM TaxonomyNode TO TaxonomyNode, label STRING);
CREATE REL TABLE triggers      (FROM TaxonomyNode TO TaxonomyNode, label STRING);
CREATE REL TABLE invalidates   (FROM TaxonomyNode TO TaxonomyNode, label STRING);
CREATE REL TABLE caches        (FROM TaxonomyNode TO TaxonomyNode, label STRING);
CREATE REL TABLE persists      (FROM TaxonomyNode TO TaxonomyNode, label STRING);
CREATE REL TABLE serializes    (FROM TaxonomyNode TO TaxonomyNode, label STRING);
CREATE REL TABLE uses          (FROM TaxonomyNode TO TaxonomyNode, label STRING);
CREATE REL TABLE groups        (FROM TaxonomyNode TO TaxonomyNode, label STRING);
CREATE REL TABLE owned_by      (FROM TaxonomyNode TO TaxonomyNode, label STRING);
CREATE REL TABLE contains      (FROM TaxonomyNode TO TaxonomyNode, label STRING);
CREATE REL TABLE creates       (FROM TaxonomyNode TO TaxonomyNode, label STRING);
```

The DDL block above defines all 24 tables. Rows 1–3 in the DDL are classification rels (enum lookups, no `label` property). Rows 4–19 are edge rels (typed `TaxonomyNode` → `TaxonomyNode`, all with `label STRING`).

## Drop Order

Must reverse dependency order — rel tables before referenced node tables:

```python
DROP_ORDER = [
    # 16 edge rel tables (TaxonomyNode → TaxonomyNode)
    "creates", "contains", "owned_by", "groups", "uses",
    "serializes", "persists", "caches", "invalidates", "triggers",
    "flows_to", "registers", "implements", "depends_on", "composes", "inherits",
    # 3 classification rel tables (TaxonomyNode → enum)
    "has_status", "has_domain", "has_node_type",
    # 4 enum node tables
    "Status", "RelationType", "DomainType", "NodeType",
    # main node table
    "TaxonomyNode",
]
```

## Unit 3a: _TaxonomySchemaUnit

Idempotent DDL: `DROP TABLE IF EXISTS` in `DROP_ORDER`, then `CREATE` in reverse order.

```python
DIMENSION = 384

class _TaxonomySchemaUnit(ProcessingUnit):
    def __init__(self, graph: GraphDBAdapter, dimension: int = DIMENSION) -> None:
        self._graph = graph
        self._dimension = dimension

    def process(self, context: dict, /) -> dict:
        for tbl in DROP_ORDER:
            self._graph.execute(f"DROP TABLE IF EXISTS {tbl}")
        for ddl in ALL_DDL_STATEMENTS:
            self._graph.execute(ddl)
        context["schema_created"] = True
        return context
```

## Unit 3b: _EnumPopulateUnit

Insert enum values as nodes in the 4 lookup tables. IDs are sequential from 1.

| Table | Values Source |
|-------|---------------|
| `NodeType` | `{n.node_type.value for n in taxonomy.nodes.values()}` sorted |
| `DomainType` | `{n.domain.value for n in taxonomy.nodes.values()}` sorted |
| `Status` | `{n.status.value for n in taxonomy.nodes.values()}` sorted |
| `RelationType` | `[rt.value for rt in RelationType]` sorted (always all 16) |

```python
class _EnumPopulateUnit(ProcessingUnit):
    def __init__(self, graph: GraphDBAdapter) -> None:
        self._graph = graph

    def process(self, context: dict, /) -> dict:
        taxonomy: TaxonomyGraph = context["taxonomy_graph"]
        enums = {
            "NodeType": sorted({n.node_type.value for n in taxonomy.nodes.values()}),
            "DomainType": sorted({n.domain.value for n in taxonomy.nodes.values()}),
            "Status": sorted({n.status.value for n in taxonomy.nodes.values()}),
            "RelationType": sorted([rt.value for rt in RelationType]),
        }
        for tbl_name, values in enums.items():
            for i, val in enumerate(values, 1):
                self._graph.execute(
                    f"CREATE (n:{tbl_name} {{id: $id, name: $name}})",
                    {"id": i, "name": val},
                )
        context["enum_counts"] = {k: len(v) for k, v in enums.items()}
        return context
```

## Unit 3c: _TaxonomyNodeInsertUnit

Batch-insert all taxonomy nodes with embeddings. Sequential IDs from 1.

```python
class _TaxonomyNodeInsertUnit(ProcessingUnit):
    def __init__(self, graph: GraphDBAdapter) -> None:
        self._graph = graph

    def process(self, context: dict, /) -> dict:
        taxonomy: TaxonomyGraph = context["taxonomy_graph"]
        embeddings: np.ndarray = context["embeddings"]
        items: list[dict] = context["items"]

        uuid_to_int: dict[UUID, int] = {}
        for i, node_id in enumerate(taxonomy.nodes):
            uuid_to_int[node_id] = i + 1
        context["uuid_to_int"] = uuid_to_int

        for i, node in enumerate(taxonomy.nodes.values()):
            int_id = uuid_to_int[node.id]
            emb = embeddings[i].tolist() if i < len(embeddings) else [0.0] * DIMENSION
            self._graph.insert_node("TaxonomyNode", {
                "id": int_id,
                "uuid": str(node.id),
                "name": node.name,
                "description": node.description or "",
                "source_file": node.source_file or "",
                "embedding": emb,
            })

        context["nodes_inserted"] = len(taxonomy.nodes)
        return context
```

## Unit 3d: _ClassifyUnit

Create `has_node_type`, `has_domain`, `has_status` rels for every node.

```python
class _ClassifyUnit(ProcessingUnit):
    def __init__(self, graph: GraphDBAdapter) -> None:
        self._graph = graph

    def process(self, context: dict, /) -> dict:
        taxonomy: TaxonomyGraph = context["taxonomy_graph"]
        uuid_to_int: dict[UUID, int] = context["uuid_to_int"]

        for node in taxonomy.nodes.values():
            nid = uuid_to_int.get(node.id)
            if nid is None:
                continue  # node was filtered out
            self._graph.execute(
                "MATCH (n:TaxonomyNode), (t:NodeType), (d:DomainType), (s:Status) "
                "WHERE n.id = $nid AND t.name = $nt AND d.name = $dn AND s.name = $st "
                "CREATE (n)-[:has_node_type]->(t), "
                "(n)-[:has_domain]->(d), "
                "(n)-[:has_status]->(s)",
                {
                    "nid": nid,
                    "nt": node.node_type.value,
                    "dn": node.domain.value,
                    "st": node.status.value,
                },
            )

        context["classifications_created"] = sum(
            1 for n in taxonomy.nodes.values() if uuid_to_int.get(n.id)
        ) * 3
        return context
```

## Unit 3e: _TaxonomyEdgeUnit

Create all typed edge relationships from `taxonomy.edges`. Skips edges whose source or target UUID is not in `uuid_to_int` (e.g., after `node_types` filtering).

```python
class _TaxonomyEdgeUnit(ProcessingUnit):
    def __init__(self, graph: GraphDBAdapter) -> None:
        self._graph = graph

    def process(self, context: dict, /) -> dict:
        taxonomy: TaxonomyGraph = context["taxonomy_graph"]
        uuid_to_int: dict[UUID, int] = context["uuid_to_int"]
        inserted = 0

        for edge in taxonomy.edges:
            src_id = uuid_to_int.get(edge.source_id)
            tgt_id = uuid_to_int.get(edge.target_id)
            if src_id is None or tgt_id is None:
                continue  # silent skip for filtered-out nodes
            self._graph.execute(
                f"MATCH (a:TaxonomyNode), (b:TaxonomyNode) "
                f"WHERE a.id = $src AND b.id = $tgt "
                f"CREATE (a)-[r:{edge.relation.value}]->(b) "
                f"SET r.label = $label",
                {"src": src_id, "tgt": tgt_id, "label": edge.label or ""},
            )
            inserted += 1

        context["edges_inserted"] = inserted
        return context
```

## TaxonomyGraphStorageStage

```python
class _TaxonomyGraphStorageStage(Stage):
    def __init__(self, graph: GraphDBAdapter, dimension: int) -> None:
        super().__init__("taxonomy_graph_storage", [
            _TaxonomySchemaUnit(graph, dimension),
            _EnumPopulateUnit(graph),
            _TaxonomyNodeInsertUnit(graph),
            _ClassifyUnit(graph),
            _TaxonomyEdgeUnit(graph),
        ])

    def execute(self, context: dict, /) -> dict:
        for unit in self.units:
            context = unit.process(context)
        return context
```

## Edge Cases

### Zero Nodes
- Schema stage still creates all 24 tables (DDL is independent of data)
- `NodeType`, `DomainType`, `Status` enum tables are empty. `RelationType` always has all 16 values
- No nodes to insert, classify, or edge-connect
- `embeddings` is `(0, 384)` — no issue for Kuzu

### node_types Filtered Output with Cross-References
- `items` list is filtered, but `taxonomy_graph` is the full unfiltered graph
- `NodeInsertUnit` iterates `taxonomy.nodes.values()` — only nodes in `uuid_to_int` get inserted (which matches the filtered set)
- `ClassifyUnit` checks `uuid_to_int.get(node.id)` — nodes not in the filtered set are skipped
- `EdgeUnit` checks both `source_id` and `target_id` — edges referencing filtered-out nodes are silently skipped

### Idempotency
- `DROP TABLE IF EXISTS` before `CREATE` ensures clean state every run
- Taxonomy data is fully regenerated each time
- No incremental update support (deferred)
- If pipeline fails mid-stage, caller should use a fresh DB connection

### Embedding Count Mismatch
- If `embeddings` has fewer rows than `taxonomy.nodes.values()`, remaining nodes get zero-vector embeddings (`[0.0] * DIMENSION`)
- This indicates a bug upstream — no recovery attempted

### Duplicate PK on Re-run (Without Drop)
- If pipeline is called twice without a fresh DB, `DROP TABLE IF EXISTS` in the schema unit handles cleanup
- Without the schema unit, Kuzu raises `PK violation` on duplicate `id` — this is intentional
