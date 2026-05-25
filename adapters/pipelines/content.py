"""Content ingestion pipeline — end-to-end content ingestion pipeline."""

from __future__ import annotations

from typing import Any, Literal

from adapters.interfaces import EmbeddingAdapter, GraphDBAdapter, VectorIndexAdapter
from adapters.pipeline import Loader, Pipeline, Stage
from adapters.recovery import RecoveryConfig
from adapters.parsers.router import ParserRouter
from adapters.stages.embed import _EmbedStage
from adapters.stages.enrichment import EnrichmentStage
from adapters.stages.graph_storage import _GraphStorageStage
from adapters.stages.load import _LoaderStage
from adapters.stages.parse import _ParseAndCollectStage
from adapters.stages.vector_index import _VectorIndexStage
from adapters.cache._manager import CacheManager
from adapters.cache._stages.cache_filter import CacheFilterStage
from adapters.cache._stages.cached_embedding import CachedEmbeddingAdapter


class IngestionPipeline(Pipeline):
    def __init__(
        self,
        embedder: EmbeddingAdapter,
        graph: GraphDBAdapter,
        vector_index: VectorIndexAdapter,
        loader: Loader | None = None,
        router: ParserRouter | None = None,
        extensions: dict | None = None,
        mode: Literal["recreate", "incremental"] = "incremental",
        cache_manager: CacheManager | None = None,
        recovery_config: RecoveryConfig | None = None,
    ) -> None:
        self._mode = mode
        self._vector_index = vector_index
        stages: list[Stage] = []

        if cache_manager is not None:
            stages.append(CacheFilterStage(cache_manager))
            embedder = CachedEmbeddingAdapter(embedder, cache_manager.embeddings)

        if loader is not None:
            stages.append(_LoaderStage(loader))
        if router is not None:
            stages.append(_ParseAndCollectStage(router, extensions or {}))
        stages += [
            EnrichmentStage(graph, embedder.dimension),
            _EmbedStage(embedder),
            _GraphStorageStage(graph, embedder.dimension, mode),
            _VectorIndexStage(vector_index),
        ]
        super().__init__(stages, recovery_config=recovery_config)

    def run(self, items: list[dict] | None = None, source: Any = None, /) -> dict:
        payload = {}
        if source is not None:
            payload["source"] = source
        elif items is not None:
            payload["items"] = items
        else:
            raise ValueError("Either items or source must be provided")
        payload = self._run_stages(payload)
        items_ = payload.get("items", [])
        artifacts_ = payload.get("artifacts", None)
        result: dict = {
            "items_processed": len(items_),
            "artifacts_created": len(artifacts_) if artifacts_ is not None else 0,
            "nodes_created": len(artifacts_) if artifacts_ is not None else len(items_),
        }
        if payload.get("pipeline_errors"):
            result["pipeline_errors"] = payload["pipeline_errors"]
        return result
