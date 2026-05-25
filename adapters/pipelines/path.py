"""Path pipeline — scans filesystem and creates path taxonomy nodes in Kuzu."""

from __future__ import annotations

import hashlib
from typing import Any

import numpy as np

from adapters.graph import KuzuGraphAdapter
from adapters.interfaces import EmbeddingAdapter, VectorIndexAdapter
from adapters.pipeline import Pipeline, ProcessingUnit, Stage
from adapters.recovery import RecoveryConfig
from adapters.stages.enrichment import EnrichmentStage
from adapters.stages.embed import _EmbedStage
from adapters.stages.path_scan import PathScanStage, PathScanner
from adapters.stages.path_to_taxonomy import PathToTaxonomyConverter, PathToTaxonomyStage
from adapters.cache._manager import CacheManager
from adapters.cache._stages.cache_filter import CacheFilterStage


class _PathDescriptionGenerator(ProcessingUnit):
    """Generates description items for Folder/File/Layer nodes from Kuzu."""

    def __init__(self, graph: KuzuGraphAdapter, dimension: int = 384) -> None:
        self._graph = graph
        self._dimension = dimension

    def process(self, payload: dict, /) -> dict:
        items = []

        self._add_folder_items(items)
        self._add_file_items(items)
        self._add_layer_items(items)

        payload["items"] = items
        return payload

    def _add_folder_items(self, items: list[dict]) -> None:
        try:
            folders = self._graph.execute(
                "MATCH (f:Folder)-[:FOLDER_HAS_PATH]->(p:Path) "
                "WHERE f.lifecycle_state = 'active' "
                "RETURN f.id AS id, f.name AS name, f.path_hash AS path_hash, "
                "f.is_entry_point AS is_entry_point, p.path_str AS source_path"
            )
            for f in folders:
                name = f["name"] or ""
                is_ep = f["is_entry_point"] or False
                sp = f["source_path"] or ""
                items.append({
                    "id": f["id"],
                    "name": name,
                    "source_path": sp,
                    "text": f"Folder: {name}, entry_point: {is_ep}",
                    "table": "Folder",
                })
        except Exception:
            pass

    def _add_file_items(self, items: list[dict]) -> None:
        try:
            files = self._graph.execute(
                "MATCH (f:File)-[:FILE_HAS_PATH]->(p:Path) "
                "WHERE f.lifecycle_state = 'active' "
                "RETURN f.id AS id, f.name AS name, f.path_hash AS path_hash, "
                "f.file_size AS file_size, f.extension AS extension, "
                "p.path_str AS source_path"
            )
            for f in files:
                name = f["name"] or ""
                ext = f["extension"] or ""
                size = f["file_size"] or -1
                sp = f["source_path"] or ""
                items.append({
                    "id": f["id"],
                    "name": name,
                    "source_path": sp,
                    "text": f"File: {name}, extension: {ext}, size: {size}",
                    "table": "File",
                })
        except Exception:
            pass

    def _add_layer_items(self, items: list[dict]) -> None:
        try:
            layers = self._graph.execute(
                "MATCH (l:Layer) WHERE l.lifecycle_state = 'active' "
                "RETURN l.id AS id, l.name AS name, l.level AS level, "
                "l.file_count AS file_count, l.folder_count AS folder_count"
            )
            for l in layers:
                name = l["name"] or ""
                level = l["level"] or 0
                fc = l["file_count"] or 0
                foc = l["folder_count"] or 0
                items.append({
                    "id": l["id"],
                    "name": name,
                    "source_path": "",
                    "text": f"Layer: {name}, level: {level}, files: {fc}, folders: {foc}",
                    "table": "Layer",
                })
        except Exception:
            pass


class _PathEmbeddingPersistence(ProcessingUnit):
    """Writes computed embeddings back to Folder/File/Layer nodes in Kuzu."""

    def __init__(self, graph: KuzuGraphAdapter, dimension: int = 384) -> None:
        self._graph = graph
        self._dimension = dimension

    def process(self, payload: dict, /) -> dict:
        items = payload.get("items", [])
        embeddings: np.ndarray = payload.get("embeddings", np.empty((0, self._dimension)))
        if not items or embeddings.size == 0:
            return payload

        for i, item in enumerate(items):
            table = item.get("table")
            node_id = item.get("id")
            if not table or not node_id:
                continue
            emb = embeddings[i].tolist() if i < len(embeddings) else [0.0] * self._dimension
            try:
                self._graph.execute(
                    f"MATCH (n:{table} {{id: $id}}) SET n.embedding = $emb",
                    {"id": node_id, "emb": emb},
                )
            except Exception:
                pass
        return payload


class PathPipeline(Pipeline):
    def __init__(
        self,
        graph: KuzuGraphAdapter,
        embedder: EmbeddingAdapter | None = None,
        file_patterns: set[str] | None = None,
        cache_manager: CacheManager | None = None,
        vector_index: VectorIndexAdapter | None = None,
        recovery_config: RecoveryConfig | None = None,
        dimension: int = 384,
    ) -> None:
        self._graph = graph
        self._embedder = embedder
        self._file_patterns = file_patterns
        self._cache_manager = cache_manager
        self._vector_index = vector_index
        self._dimension = dimension
        super().__init__([], recovery_config=recovery_config)

    def run(self, input_data: dict | None = None, /) -> dict:
        data = input_data or {}
        entry_point = data.get("entry_point_path") or data.get("source")
        if not entry_point:
            raise ValueError("entry_point_path is required in input_data")

        scanner = PathScanner(self._file_patterns)
        converter = PathToTaxonomyConverter(self._graph)
        self.stages = [
            PathScanStage(scanner),
        ]
        if self._cache_manager is not None:
            self.stages.append(CacheFilterStage(self._cache_manager))
        self.stages.append(PathToTaxonomyStage(converter, vector_index=self._vector_index, cache_manager=self._cache_manager))

        if self._embedder is not None:
            self.stages += [
                _PathDescriptionGeneratorUnit(self._graph, self._dimension),
                EnrichmentStage(self._graph, self._dimension),
                _EmbedStage(self._embedder),
                _PathEmbeddingPersistenceUnit(self._graph, self._dimension),
            ]

        payload = {"source": entry_point, "entry_point_path": entry_point}
        if data:
            payload.update(data)

        payload = self._run_stages(payload)

        result = {
            "path_count": payload.get("path_count", 0),
            "path_nodes_count": payload.get("path_nodes_count", 0),
            "path_taxonomy_metrics": payload.get("path_taxonomy_metrics", {}),
            "cache_classification": payload.get("cache_classification", {}),
            "path_content_ids_removed": payload.get("path_content_ids_removed", 0),
        }
        if payload.get("pipeline_errors"):
            result["pipeline_errors"] = payload["pipeline_errors"]
        return result


class _PathDescriptionGeneratorUnit(Stage):
    def __init__(self, graph: KuzuGraphAdapter, dimension: int = 384) -> None:
        super().__init__("path_description_gen", [_PathDescriptionGenerator(graph, dimension)])

    def execute(self, payload: dict, /) -> dict:
        for unit in self.units:
            payload = unit.process(payload)
        return payload


class _PathEmbeddingPersistenceUnit(Stage):
    def __init__(self, graph: KuzuGraphAdapter, dimension: int = 384) -> None:
        super().__init__("path_embedding_persist", [_PathEmbeddingPersistence(graph, dimension)])

    def execute(self, payload: dict, /) -> dict:
        for unit in self.units:
            payload = unit.process(payload)
        return payload
