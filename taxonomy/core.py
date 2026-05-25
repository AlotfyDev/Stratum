"""
Stratum — Architectural Taxonomy Core
======================================

Executable Python graph representing the complete system architecture.
Every taxonomy node is a first-class object with relationships, source references,
and validation capabilities.

Sub-documents build SubGraphs that wire back to the main TaxonomyGraph.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any
from uuid import UUID, uuid4, uuid5, NAMESPACE_DNS


# ──────────────────────────────────────────────
# Enums
# ──────────────────────────────────────────────

class DomainType(str, Enum):
    ENTITY = "entity"
    LAYER = "layer"
    CROSS_DOMAIN = "cross_domain"
    PIPELINE = "pipeline"
    ENUM = "enum"
    PATTERN = "pattern"
    CONCEPT = "concept"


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
    PATH = "path"
    FOLDER = "folder"
    FILE = "file"
    LAYER = "layer"
    PROPERTY = "property"
    METHOD = "method"
    MODULE = "module"
    CONCEPT = "concept"


class RelationType(str, Enum):
    INHERITS = "inherits"
    COMPOSES = "composes"
    DEPENDS_ON = "depends_on"
    IMPLEMENTS = "implements"
    REGISTERS = "registers"
    FLOWS_TO = "flows_to"
    TRIGGERS = "triggers"
    INVALIDATES = "invalidates"
    CACHES = "caches"
    PERSISTS = "persists"
    SERIALIZES = "serializes"
    USES = "uses"
    GROUPS = "groups"
    OWNED_BY = "owned_by"
    CONTAINS = "contains"
    CREATES = "creates"
    ASSOCIATED_WITH = "associated_with"
    HAS_PATH = "has_path"


class SemanticRelationType(str, Enum):
    IMPORTS = "imports"
    REFERENCES = "references"
    SIMILAR_TO = "similar_to"
    PRECEDES = "precedes"
    GROUPED_WITH = "grouped_with"
    CONTAINS_SEMANTIC = "contains_semantic"
    CUSTOM = "custom"


class RelationDirection(str, Enum):
    OUTBOUND = "outbound"
    INBOUND = "inbound"
    BIDIRECTIONAL = "bidirectional"


class Status(str, Enum):
    DOCUMENTED = "documented"
    PARTIAL = "partial"
    PLANNED = "planned"
    MISSING = "missing"


# ──────────────────────────────────────────────
# TaxonomyNode Schema Constant
# ──────────────────────────────────────────────

TAXONOMY_NODE_SCHEMA: dict[str, str] = {
    "id": "STRING",
    "uuid": "STRING",
    "name": "STRING",
    "node_type": "STRING",
    "domain": "STRING",
    "status": "STRING",
    "description": "STRING",
    "source_file": "STRING",
    "lifecycle_state": "STRING",
    "depth": "INT64",
    "extension": "STRING",
    "path_hash": "STRING",
    "file_size": "INT64",
    "is_dir": "BOOL",
    "artifact_type": "STRING",
    "parent_path": "STRING",
    "modified_time": "DOUBLE",
}


# ──────────────────────────────────────────────
# TaxonomyNode
# ──────────────────────────────────────────────

@dataclass
class TaxonomyNode:
    id: UUID | None = field(default=None)
    name: str = ""
    node_type: NodeType = NodeType.CONCEPT
    domain: DomainType = DomainType.CONCEPT
    description: str = ""
    source_file: str = ""
    source_line: int = 0
    parent_id: UUID | None = None
    status: Status = Status.PLANNED
    lifecycle_state: str = "active"
    is_entry_point: bool = False
    properties: list[str] = field(default_factory=list)
    methods: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    tags: list[str] = field(default_factory=list)

    def __post_init__(self):
        if self.id is None:
            self.id = uuid5(NAMESPACE_DNS, f"taxonomy-node:{self.name}")

    def __hash__(self):
        return hash(self.id)

    def __eq__(self, other):
        if isinstance(other, TaxonomyNode):
            return self.id == other.id
        return False


# ──────────────────────────────────────────────
# TaxonomyEdge
# ──────────────────────────────────────────────

@dataclass
class TaxonomyEdge:
    source_id: UUID
    target_id: UUID
    relation: RelationType
    label: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


# ──────────────────────────────────────────────
# TaxonomyGraph
# ──────────────────────────────────────────────

class TaxonomyGraph:
    """Main architectural taxonomy graph."""

    def __init__(self, name: str = ""):
        self.name = name
        self.nodes: dict[UUID, TaxonomyNode] = {}
        self.edges: list[TaxonomyEdge] = []
        self._name_index: dict[str, UUID] = {}

    # ── Node Operations ──

    def add_node(self, node: TaxonomyNode) -> TaxonomyNode:
        self.nodes[node.id] = node
        self._name_index[node.name] = node.id
        if node.parent_id and node.parent_id in self.nodes:
            self.edges.append(TaxonomyEdge(
                source_id=node.parent_id,
                target_id=node.id,
                relation=RelationType.CONTAINS,
            ))
        return node

    def get_node(self, node_id: UUID) -> TaxonomyNode | None:
        return self.nodes.get(node_id)

    def get_node_by_name(self, name: str) -> TaxonomyNode | None:
        uid = self._name_index.get(name)
        return self.nodes.get(uid) if uid else None

    def remove_node(self, node_id: UUID) -> None:
        node = self.nodes.pop(node_id, None)
        if node:
            self._name_index.pop(node.name, None)
        self.edges = [e for e in self.edges
                      if e.source_id != node_id and e.target_id != node_id]

    # ── Edge Operations ──

    def add_edge(self, edge: TaxonomyEdge) -> TaxonomyEdge:
        self.edges.append(edge)
        return edge

    def add_relation(self, source: str | UUID, target: str | UUID,
                     relation: RelationType, label: str = "") -> TaxonomyEdge:
        source_id = self._resolve(source)
        target_id = self._resolve(target)
        if source_id is None or target_id is None:
            raise ValueError(f"Node not found: source={source}, target={target}")
        return self.add_edge(TaxonomyEdge(
            source_id=source_id,
            target_id=target_id,
            relation=relation,
            label=label,
        ))

    # ── Queries ──

    def children_of(self, node_id: UUID) -> list[TaxonomyNode]:
        return [self.nodes[e.target_id] for e in self.edges
                if e.source_id == node_id and e.relation == RelationType.CONTAINS]

    def parents_of(self, node_id: UUID) -> list[TaxonomyNode]:
        return [self.nodes[e.source_id] for e in self.edges
                if e.target_id == node_id and e.relation == RelationType.CONTAINS]

    def dependencies_of(self, node_id: UUID) -> list[TaxonomyNode]:
        return [self.nodes[e.target_id] for e in self.edges
                if e.source_id == node_id and e.relation == RelationType.DEPENDS_ON]

    def dependents_of(self, node_id: UUID) -> list[TaxonomyNode]:
        return [self.nodes[e.source_id] for e in self.edges
                if e.target_id == node_id and e.relation == RelationType.DEPENDS_ON]

    def nodes_by_domain(self, domain: DomainType) -> list[TaxonomyNode]:
        return [n for n in self.nodes.values() if n.domain == domain]

    def nodes_by_status(self, status: Status) -> list[TaxonomyNode]:
        return [n for n in self.nodes.values() if n.status == status]

    def nodes_by_type(self, node_type: NodeType) -> list[TaxonomyNode]:
        return [n for n in self.nodes.values() if n.node_type == node_type]

    def impact_analysis(self, node_id: UUID) -> dict[str, list[TaxonomyNode]]:
        """Find all nodes affected if this node changes."""
        affected: set[UUID] = set()
        self._walk_dependents(node_id, affected)
        self._walk_composes(node_id, affected)
        return {
            "direct_dependents": [self.nodes[uid] for uid in self._direct_dependents(node_id)],
            "transitive_dependents": [self.nodes[uid] for uid in affected
                                      if uid not in self._direct_dependents(node_id)],
            "composed_children": [self.nodes[uid] for uid in self._composed_children(node_id)],
        }

    def _walk_dependents(self, node_id: UUID, visited: set[UUID]) -> None:
        for edge in self.edges:
            if edge.target_id == node_id and edge.relation in (
                RelationType.DEPENDS_ON, RelationType.IMPLEMENTS, RelationType.INHERITS
            ):
                if edge.source_id not in visited:
                    visited.add(edge.source_id)
                    self._walk_dependents(edge.source_id, visited)

    def _walk_composes(self, node_id: UUID, visited: set[UUID]) -> None:
        for edge in self.edges:
            if edge.source_id == node_id and edge.relation == RelationType.COMPOSES:
                if edge.target_id not in visited:
                    visited.add(edge.target_id)
                    self._walk_composes(edge.target_id, visited)

    def _direct_dependents(self, node_id: UUID) -> set[UUID]:
        return {e.source_id for e in self.edges
                if e.target_id == node_id and e.relation == RelationType.DEPENDS_ON}

    def _composed_children(self, node_id: UUID) -> set[UUID]:
        return {e.target_id for e in self.edges
                if e.source_id == node_id and e.relation == RelationType.COMPOSES}

    # ── Validation ──

    def validate(self) -> list[str]:
        errors: list[str] = []
        for node in self.nodes.values():
            if not node.name:
                errors.append(f"Node {node.id}: missing name")
            if node.parent_id and node.parent_id not in self.nodes:
                errors.append(f"Node {node.name}: orphan parent_id={node.parent_id}")
        for edge in self.edges:
            if edge.source_id not in self.nodes:
                errors.append(f"Edge: missing source {edge.source_id}")
            if edge.target_id not in self.nodes:
                errors.append(f"Edge: missing target {edge.target_id}")
        return errors

    def coverage_report(self) -> dict[str, Any]:
        total = len(self.nodes)
        by_status = {}
        for status in Status:
            count = len(self.nodes_by_status(status))
            by_status[status.value] = count
        by_domain = {}
        for domain in DomainType:
            count = len(self.nodes_by_domain(domain))
            by_domain[domain.value] = count
        return {
            "total_nodes": total,
            "total_edges": len(self.edges),
            "by_status": by_status,
            "by_domain": by_domain,
            "validation_errors": self.validate(),
            "coverage_pct": round(
                (by_status.get("documented", 0) + by_status.get("partial", 0)) / total * 100, 1
            ) if total else 0,
        }

    # ── SubGraph Merging ──

    def merge_subgraph(self, subgraph: SubGraph) -> None:
        """Merge a sub-graph into the main taxonomy graph."""
        for node in subgraph.nodes.values():
            if node.id not in self.nodes:
                self.add_node(node)
        for edge in subgraph.edges:
            self.add_edge(edge)
        for bridge in subgraph.bridges:
            self.add_edge(bridge)

    # ── Helpers ──

    def _resolve(self, ref: str | UUID) -> UUID | None:
        if isinstance(ref, UUID):
            return ref
        uid = self._name_index.get(ref)
        return uid if uid else None

    def __repr__(self):
        return f"<TaxonomyGraph '{self.name}' nodes={len(self.nodes)} edges={len(self.edges)}>"


# ──────────────────────────────────────────────
# SubGraph
# ──────────────────────────────────────────────

class TaxonomySubGraph:
    """
    Per-document sub-graph that wires back to the main TaxonomyGraph.

    Usage:
        sg = TaxonomySubGraph("pipeline_scan", main_graph)
        stage1 = sg.add_node(TaxonomyNode(name="ValidateStartingPoint", ...))
        sg.bridge(stage1.id, "ScanPipeline", RelationType.IMPLEMENTS)
        main_graph.merge_subgraph(sg)
    """

    def __init__(self, name: str, parent_graph: TaxonomyGraph):
        self.name = name
        self.parent = parent_graph
        self.nodes: dict[UUID, TaxonomyNode] = {}
        self.edges: list[TaxonomyEdge] = []
        self.bridges: list[TaxonomyEdge] = []
        self._name_index: dict[str, UUID] = {}

    def add_node(self, node: TaxonomyNode) -> TaxonomyNode:
        self.nodes[node.id] = node
        self._name_index[node.name] = node.id
        if node.parent_id:
            if node.parent_id in self.nodes:
                self.edges.append(TaxonomyEdge(
                    source_id=node.parent_id,
                    target_id=node.id,
                    relation=RelationType.CONTAINS,
                ))
        return node

    def bridge(self, sub_node: str | UUID, main_node: str | UUID,
               relation: RelationType, label: str = "") -> TaxonomyEdge:
        """Create a bridge edge from this sub-graph to the parent graph."""
        sub_id = self._resolve(sub_node)
        main_id = self.parent._resolve(main_node) if isinstance(main_node, str) else main_node
        if sub_id is None or main_id is None:
            raise ValueError(f"Bridge failed: sub={sub_node}, main={main_node}")
        bridge = TaxonomyEdge(
            source_id=sub_id,
            target_id=main_id,
            relation=relation,
            label=label or f"{self.name} → {main_node}",
        )
        self.bridges.append(bridge)
        return bridge

    def validate_references(self) -> list[str]:
        """Check that all bridge targets exist in the parent graph."""
        errors: list[str] = []
        for bridge in self.bridges:
            if bridge.target_id not in self.parent.nodes:
                errors.append(f"Bridge target missing: {bridge.target_id}")
            if bridge.source_id not in self.nodes:
                errors.append(f"Bridge source missing: {bridge.source_id}")
        return errors

    def coverage_check(self) -> dict[str, Any]:
        """Check coverage of this sub-graph against parent requirements."""
        return {
            "subgraph": self.name,
            "nodes": len(self.nodes),
            "edges": len(self.edges),
            "bridges": len(self.bridges),
            "validation_errors": self.validate_references(),
        }

    def _resolve(self, ref: str | UUID) -> UUID | None:
        if isinstance(ref, UUID):
            return ref
        return self._name_index.get(ref)

    def __repr__(self):
        return f"<TaxonomySubGraph '{self.name}' nodes={len(self.nodes)} bridges={len(self.bridges)}>"


# Backward compatibility alias
SubGraph = TaxonomySubGraph
