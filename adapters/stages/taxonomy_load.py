"""Taxonomy load stage — loads a TaxonomyGraph into pipeline items."""

from __future__ import annotations

import hashlib

from adapters.pipeline import ProcessingUnit, Stage, Loader
from taxonomy.core import TaxonomyGraph


class TaxonomyLoader(Loader):
    def __init__(self, build_fn=None, node_types: frozenset[str] | None = None) -> None:
        self._build_fn = build_fn
        self._node_types = node_types
        self._graph: TaxonomyGraph | None = None

    def get_graph(self) -> TaxonomyGraph:
        if self._graph is None:
            raise RuntimeError("No graph loaded yet. Call load() first.")
        return self._graph

    def load(self, source: Any = None, /) -> list[dict]:
        if isinstance(source, TaxonomyGraph):
            graph = source
        elif self._build_fn is not None:
            graph = self._build_fn()
        else:
            graph = TaxonomyGraph()
        self._graph = graph
        items = []
        for node in graph.nodes.values():
            id_ = int(hashlib.sha256(str(node.id).encode()).hexdigest(), 16) % (2**63 - 1)
            items.append({
                "id": id_,
                "uuid": str(node.id),
                "name": node.name,
                "description": node.description,
                "text": f"{node.name}: {node.description}",
                "label": node.domain.value,
                "source_file": node.source_file,
                "node_type": node.node_type.value,
                "domain": node.domain.value,
                "status": node.status.value,
                "properties": {},
            })
        if self._node_types is not None:
            items = [it for it in items if it.get("node_type") in self._node_types]
        return items


class _TaxonomyLoadUnit(ProcessingUnit):
    def __init__(self, loader: TaxonomyLoader) -> None:
        self._loader = loader

    def process(self, payload: dict, /) -> dict:
        source = payload.get("source")
        payload["items"] = self._loader.load(source)
        payload["taxonomy_graph"] = self._loader.get_graph()
        return payload


class _TaxonomyLoadStage(Stage):
    def __init__(self, loader: TaxonomyLoader) -> None:
        super().__init__("taxonomy_load", [_TaxonomyLoadUnit(loader)])

    def execute(self, payload: dict, /) -> dict:
        for unit in self.units:
            payload = unit.process(payload)
        return payload
