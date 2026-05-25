"""Taxonomy graph storage stage — stores taxonomy nodes, enums, and edges in a graph database."""

from __future__ import annotations

from uuid import UUID

import numpy as np

from adapters.interfaces import GraphDBAdapter
from adapters.pipeline import ProcessingUnit, Stage
from adapters.stages.taxonomy_diff import LifecycleEdgeState, LifecycleNodeState
from taxonomy.core import TaxonomyGraph, RelationType, TAXONOMY_NODE_SCHEMA


DROP_ORDER = [
    "creates", "contains", "owned_by", "groups", "uses",
    "serializes", "persists", "caches", "invalidates", "triggers",
    "flows_to", "registers", "implements", "depends_on", "composes", "inherits",
    "has_status", "has_domain", "has_node_type",
    "CONTEXT_HAS_TAXONOMYNODE",
    "Status", "RelationType", "DomainType", "NodeType",
    "TaxonomyNode",
]


class _TaxonomySchemaUnit(ProcessingUnit):
    def __init__(self, graph: GraphDBAdapter, dimension: int = 384) -> None:
        self._graph = graph
        self._dimension = dimension

    def process(self, payload: dict, /) -> dict:
        for tbl in DROP_ORDER:
            self._graph.execute(f"DROP TABLE IF EXISTS {tbl}")
        schema = dict(TAXONOMY_NODE_SCHEMA)
        schema["embedding"] = f"FLOAT[{self._dimension}]"
        self._graph.create_node_table("TaxonomyNode", schema, "id")
        for tbl in ("NodeType", "DomainType", "RelationType", "Status"):
            self._graph.create_node_table(tbl, {"id": "INT64", "name": "STRING"}, "id")
        self._graph.create_rel_table("has_node_type", "TaxonomyNode", "NodeType", {"lifecycle_state": "STRING"})
        self._graph.create_rel_table("has_domain", "TaxonomyNode", "DomainType", {"lifecycle_state": "STRING"})
        self._graph.create_rel_table("has_status", "TaxonomyNode", "Status", {"lifecycle_state": "STRING"})
        for rt in RelationType:
            self._graph.create_rel_table(rt.value, "TaxonomyNode", "TaxonomyNode", {"label": "STRING", "lifecycle_state": "STRING"})
        payload["schema_created"] = True
        return payload


class _EnumPopulateUnit(ProcessingUnit):
    def __init__(self, graph: GraphDBAdapter) -> None:
        self._graph = graph

    def process(self, payload: dict, /) -> dict:
        taxonomy: TaxonomyGraph = payload["taxonomy_graph"]
        enums = {
            "NodeType": sorted({n.node_type.value for n in taxonomy.nodes.values()}),
            "DomainType": sorted({n.domain.value for n in taxonomy.nodes.values()}),
            "Status": sorted({n.status.value for n in taxonomy.nodes.values()}),
            "RelationType": sorted([rt.value for rt in RelationType]),
        }
        for tbl_name, values in enums.items():
            for i, val in enumerate(values, 1):
                self._graph.execute(
                    f"MERGE (e:{tbl_name} {{id: $id, name: $name}})",
                    {"id": i, "name": val},
                )
        payload["enum_counts"] = {k: len(v) for k, v in enums.items()}
        return payload


class _TaxonomyNodeInsertUnit(ProcessingUnit):
    def __init__(self, graph: GraphDBAdapter, dimension: int = 384) -> None:
        self._graph = graph
        self._dimension = dimension

    def process(self, payload: dict, /) -> dict:
        taxonomy: TaxonomyGraph = payload["taxonomy_graph"]
        embeddings: np.ndarray = payload["embeddings"]
        items: list[dict] = payload["items"]

        item_by_uuid: dict[str, dict] = {}
        uuid_to_item_idx: dict[str, int] = {}
        for idx, item in enumerate(items):
            u = item.get("uuid")
            if u:
                item_by_uuid[u] = item
                uuid_to_item_idx[u] = idx

        created = 0
        updated = 0
        new_node_ids: list[int] = []

        for node in taxonomy.nodes.values():
            node_id_str = str(node.id)
            uuid_str = node_id_str
            item = item_by_uuid.get(uuid_str)
            if item is not None:
                item_idx = uuid_to_item_idx[uuid_str]
                emb = embeddings[item_idx].tolist() if item_idx < len(embeddings) else [0.0] * self._dimension
            else:
                emb = [0.0] * self._dimension

            existing = self._graph.execute(
                "MATCH (n:TaxonomyNode {id: $id}) RETURN count(*) AS cnt",
                {"id": node_id_str},
            )
            if existing[0]["cnt"] > 0:
                self._graph.update_node("TaxonomyNode", node_id_str, {
                    "name": node.name,
                    "description": node.description or "",
                    "source_file": node.source_file or "",
                    "embedding": emb,
                    "lifecycle_state": "active",
                })
                updated += 1
            else:
                self._graph.insert_node("TaxonomyNode", {
                    "id": node_id_str,
                    "uuid": uuid_str,
                    "name": node.name,
                    "description": node.description or "",
                    "source_file": node.source_file or "",
                    "embedding": emb,
                    "lifecycle_state": "active",
                })
                created += 1
                if item is not None:
                    new_node_ids.append(item["id"])

        payload["nodes_inserted"] = created
        payload["nodes_updated"] = updated
        payload["new_node_ids"] = new_node_ids
        return payload


class _ClassifyUnit(ProcessingUnit):
    def __init__(self, graph: GraphDBAdapter) -> None:
        self._graph = graph

    def process(self, payload: dict, /) -> dict:
        taxonomy: TaxonomyGraph = payload["taxonomy_graph"]
        node_lifecycle_states: dict[UUID, LifecycleNodeState] = payload.get("node_lifecycle_states", {})
        is_incremental = "node_lifecycle_states" in payload

        classifications_created = 0

        for node in taxonomy.nodes.values():
            if is_incremental:
                state = node_lifecycle_states.get(node.id, LifecycleNodeState.ACTIVE)
            else:
                state = LifecycleNodeState.CREATED

            nid = str(node.id)

            if state == LifecycleNodeState.DELETED:
                self._graph.execute(
                    "MATCH (n:TaxonomyNode {id: $nid}) "
                    "OPTIONAL MATCH (n)-[r1:has_node_type]->(:NodeType) DELETE r1 "
                    "WITH n "
                    "OPTIONAL MATCH (n)-[r2:has_domain]->(:DomainType) DELETE r2 "
                    "WITH n "
                    "OPTIONAL MATCH (n)-[r3:has_status]->(:Status) DELETE r3",
                    {"nid": nid},
                )
                continue

            if state == LifecycleNodeState.ACTIVE:
                continue

            self._graph.execute(
                "MATCH (n:TaxonomyNode {id: $nid}) "
                "OPTIONAL MATCH (n)-[r1:has_node_type]->(:NodeType) DELETE r1 "
                "WITH n "
                "OPTIONAL MATCH (n)-[r2:has_domain]->(:DomainType) DELETE r2 "
                "WITH n "
                "OPTIONAL MATCH (n)-[r3:has_status]->(:Status) DELETE r3",
                {"nid": nid},
            )

            self._graph.execute(
                "MATCH (n:TaxonomyNode {id: $nid}), (t:NodeType {name: $nt}), "
                "(d:DomainType {name: $dn}), (s:Status {name: $st}) "
                "CREATE (n)-[:has_node_type {lifecycle_state: 'active'}]->(t), "
                "(n)-[:has_domain {lifecycle_state: 'active'}]->(d), "
                "(n)-[:has_status {lifecycle_state: 'active'}]->(s)",
                {
                    "nid": nid,
                    "nt": node.node_type.value,
                    "dn": node.domain.value,
                    "st": node.status.value,
                },
            )
            classifications_created += 3

        payload["classifications_created"] = classifications_created
        return payload


class _TaxonomyEdgeUnit(ProcessingUnit):
    def __init__(self, graph: GraphDBAdapter) -> None:
        self._graph = graph

    def process(self, payload: dict, /) -> dict:
        taxonomy: TaxonomyGraph = payload["taxonomy_graph"]
        edge_lifecycle_states: dict[tuple[UUID, UUID, str], LifecycleEdgeState] = payload.get("edge_lifecycle_states", {})

        # First: handle DELETED edges
        for (src, tgt, rel_str), state in edge_lifecycle_states.items():
            if state != LifecycleEdgeState.DELETED:
                continue
            self._graph.execute(
                f"MATCH (a:TaxonomyNode {{id: $src}})-[r:{rel_str}]->(b:TaxonomyNode {{id: $tgt}}) "
                "DELETE r",
                {"src": str(src), "tgt": str(tgt)},
            )

        # Then: create or re-create edges
        inserted = 0
        for edge in taxonomy.edges:
            state = edge_lifecycle_states.get((edge.source_id, edge.target_id, edge.relation.value))

            if state == LifecycleEdgeState.ACTIVE:
                continue  # already exists and unchanged

            src_id = str(edge.source_id)
            tgt_id = str(edge.target_id)

            # For SUPERSEDED edges: delete old before creating new
            if state == LifecycleEdgeState.SUPERSEDED:
                self._graph.execute(
                    f"MATCH (a:TaxonomyNode {{id: $src}})-[r:{edge.relation.value}]->(b:TaxonomyNode {{id: $tgt}}) "
                    "DELETE r",
                    {"src": src_id, "tgt": tgt_id},
                )

            # CREATED or SUPERSEDED: create edge
            self._graph.insert_rel(edge.relation.value, src_id, tgt_id, {
                "label": edge.label or "",
                "lifecycle_state": "active",
            })
            inserted += 1

        payload["edges_inserted"] = inserted
        return payload


class _TaxonomyGraphStorageStage(Stage):
    def __init__(self, graph: GraphDBAdapter, dimension: int, mode: str = "recreate") -> None:
        units = []
        if mode == "recreate":
            units.append(_TaxonomySchemaUnit(graph, dimension))
        units += [
            _EnumPopulateUnit(graph),
            _TaxonomyNodeInsertUnit(graph, dimension),
            _ClassifyUnit(graph),
            _TaxonomyEdgeUnit(graph),
        ]
        super().__init__("taxonomy_graph_storage", units)

    def execute(self, payload: dict, /) -> dict:
        for unit in self.units:
            payload = unit.process(payload)
        return payload
