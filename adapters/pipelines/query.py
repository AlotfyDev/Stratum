"""Semantic query pipeline — embed query, vector search, graph retrieval."""

from __future__ import annotations

from adapters.interfaces import EmbeddingAdapter, GraphDBAdapter, VectorIndexAdapter
from adapters.pipeline import Pipeline
from adapters.recovery import RecoveryConfig
from adapters.stages.query import _QueryEmbedStage, _VectorSearchStage, _GraphRetrievalStage


class SemanticPipeline(Pipeline):
    def __init__(
        self,
        embedder: EmbeddingAdapter,
        graph: GraphDBAdapter,
        vector_index: VectorIndexAdapter,
        recovery_config: RecoveryConfig | None = None,
    ) -> None:
        super().__init__([
            _QueryEmbedStage(embedder),
            _VectorSearchStage(vector_index),
            _GraphRetrievalStage(graph),
        ], recovery_config=recovery_config)

    def run(self, query: str, k: int = 5) -> dict:
        payload = {"query": query, "k": k, "table_name": "Document"}
        payload = self._run_stages(payload)
        result: dict = dict(payload)
        if not payload.get("pipeline_errors"):
            result.pop("pipeline_errors", None)
        return result
