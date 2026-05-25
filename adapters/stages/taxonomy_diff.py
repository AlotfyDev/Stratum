"""Taxonomy diff stage — diffs in-memory graph vs stored Kuzu DB for lifecycle states."""

from __future__ import annotations

from enum import Enum
from uuid import UUID

from adapters.interfaces import GraphDBAdapter
from adapters.pipeline import ProcessingUnit, Stage
from taxonomy.core import RelationType, TaxonomyGraph


class LifecycleNodeState(str, Enum):
    CREATED = "created"
    ACTIVE = "active"
    UPDATED = "updated"
    RENAMED = "renamed"
    DEPRECATED = "deprecated"
    DELETED = "deleted"


class LifecycleEdgeState(str, Enum):
    CREATED = "created"
    ACTIVE = "active"
    SUPERSEDED = "superseded"
    DELETED = "deleted"


class _TaxonomyDiffUnit(ProcessingUnit):
    def __init__(self, graph: GraphDBAdapter) -> None:
        self._graph = graph

    def process(self, payload: dict, /) -> dict:
        taxonomy: TaxonomyGraph = payload["taxonomy_graph"]

        # Query stored nodes
        stored_rows = self._graph.execute(
            "MATCH (n:TaxonomyNode) RETURN n.id AS id, n.name AS name, "
            "n.description AS description, n.source_file AS src, "
            "n.lifecycle_state AS state"
        )
        stored_nodes: dict[str, dict] = {
            r["id"]: r for r in stored_rows
        }

        # Compute node lifecycle states
        node_states: dict[UUID, LifecycleNodeState] = {}
        for node in taxonomy.nodes.values():
            node_id = str(node.id)
            if node_id in stored_nodes:
                stored = stored_nodes[node_id]
                if stored["name"] != node.name or stored.get("description") != (node.description or ""):
                    node_states[node.id] = LifecycleNodeState.UPDATED
                elif stored.get("src", "") != (node.source_file or ""):
                    node_states[node.id] = LifecycleNodeState.RENAMED
                else:
                    node_states[node.id] = LifecycleNodeState.ACTIVE
            else:
                node_states[node.id] = LifecycleNodeState.CREATED

        # Deleted nodes (in stored but not in current taxonomy)
        current_ids = {str(n.id) for n in taxonomy.nodes.values()}
        for stored_id in stored_nodes:
            if stored_id not in current_ids:
                node_states[UUID(stored_id)] = LifecycleNodeState.DELETED

        # Compute edge lifecycle states
        edge_states: dict[tuple[UUID, UUID, str], LifecycleEdgeState] = {}

        # Get stored edges
        stored_edges: set[tuple[str, str, str]] = set()
        for rt in RelationType:
            try:
                edge_rows = self._graph.execute(
                    f"MATCH (a:TaxonomyNode)-[r:{rt.value}]->(b:TaxonomyNode) "
                    "RETURN a.id AS src, b.id AS tgt"
                )
                for r in edge_rows:
                    stored_edges.add((r["src"], r["tgt"], rt.value))
            except Exception:
                pass  # Table might not exist yet

        current_edges: set[tuple[str, str, str]] = {
            (str(e.source_id), str(e.target_id), e.relation.value)
            for e in taxonomy.edges
        }

        # New edges (in current but not stored)
        for src, tgt, rel in current_edges - stored_edges:
            edge_states[(UUID(src), UUID(tgt), rel)] = LifecycleEdgeState.CREATED

        # Active edges (in both)
        for src, tgt, rel in current_edges & stored_edges:
            edge_states[(UUID(src), UUID(tgt), rel)] = LifecycleEdgeState.ACTIVE

        # Deleted edges (in stored but not current)
        for src, tgt, rel in stored_edges - current_edges:
            edge_states[(UUID(src), UUID(tgt), rel)] = LifecycleEdgeState.DELETED

        payload["node_lifecycle_states"] = node_states
        payload["edge_lifecycle_states"] = edge_states

        return payload


class _TaxonomyDiffStage(Stage):
    def __init__(self, graph: GraphDBAdapter) -> None:
        super().__init__("taxonomy_diff", [_TaxonomyDiffUnit(graph)])

    def execute(self, payload: dict, /) -> dict:
        for unit in self.units:
            payload = unit.process(payload)
        return payload
