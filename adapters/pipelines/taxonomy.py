"""Taxonomy ingestion pipeline — end-to-end taxonomy ingestion."""

from __future__ import annotations

from typing import Literal

from adapters.interfaces import EmbeddingAdapter, GraphDBAdapter, VectorIndexAdapter
from adapters.pipeline import Pipeline, Stage
from adapters.recovery import RecoveryConfig
from adapters.stages.embed import _EmbedStage
from adapters.stages.enrichment import EnrichmentStage
from adapters.stages.taxonomy_diff import _TaxonomyDiffStage
from adapters.stages.taxonomy_load import _TaxonomyLoadStage, TaxonomyLoader
from adapters.stages.taxonomy_graph_storage import _TaxonomyGraphStorageStage
from adapters.stages.vector_index import _VectorIndexStage
from taxonomy.core import TaxonomyGraph
from adapters.cache._manager import CacheManager
from adapters.cache._stages.cache_filter import CacheFilterStage
from adapters.cache._stages.cached_embedding import CachedEmbeddingAdapter


class TaxonomyIngestionPipeline(Pipeline):
    def __init__(
        self,
        embedder: EmbeddingAdapter,
        graph: GraphDBAdapter,
        vector_index: VectorIndexAdapter,
        loader: TaxonomyLoader | None = None,
        dimension: int = 384,
        mode: Literal["recreate", "incremental"] = "recreate",
        cache_manager: CacheManager | None = None,
        recovery_config: RecoveryConfig | None = None,
    ) -> None:
        self._vector_index = vector_index
        self._mode = mode
        stages: list[Stage] = []

        if cache_manager is not None:
            stages.append(CacheFilterStage(cache_manager))
            embedder = CachedEmbeddingAdapter(embedder, cache_manager.embeddings)

        if loader is not None:
            stages.append(_TaxonomyLoadStage(loader))
        stages += [
            EnrichmentStage(graph, dimension),
            _EmbedStage(embedder),
        ]
        if mode == "incremental":
            stages.append(_TaxonomyDiffStage(graph))
        stages.append(_TaxonomyGraphStorageStage(graph, dimension, mode))
        stages.append(_VectorIndexStage(vector_index))
        super().__init__(stages, recovery_config=recovery_config)

    def run(self, source: TaxonomyGraph | None = None, /) -> dict:
        payload: dict = {}
        if source is not None:
            payload["source"] = source
        payload = self._run_stages(payload)
        items = payload.get("items", [])
        result: dict = {
            "items_processed": len(items),
            "nodes_created": payload.get("nodes_inserted", 0),
            "nodes_updated": payload.get("nodes_updated", 0),
            "edges_created": payload.get("edges_inserted", 0),
            "enum_tables_created": sum(payload.get("enum_counts", {}).values()),
            "vector_index_size": self._vector_index.size,
        }
        if payload.get("pipeline_errors"):
            result["pipeline_errors"] = payload["pipeline_errors"]
        return result
