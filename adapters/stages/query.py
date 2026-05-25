"""Query stages — embed query, vector search, and graph retrieval."""

from __future__ import annotations

import numpy as np

from adapters.interfaces import EmbeddingAdapter, GraphDBAdapter, VectorIndexAdapter
from adapters.pipeline import ProcessingUnit, Stage


class _QueryEmbedUnit(ProcessingUnit):
    def __init__(self, embedder: EmbeddingAdapter) -> None:
        self._embedder = embedder

    def process(self, payload: dict, /) -> dict:
        payload["query_embedding"] = self._embedder.embed_query(payload["query"])
        return payload


class _VectorSearchUnit(ProcessingUnit):
    def __init__(self, vector_index: VectorIndexAdapter) -> None:
        self._vector_index = vector_index

    def process(self, payload: dict, /) -> dict:
        query_embedding: np.ndarray = payload["query_embedding"]
        ids, distances = self._vector_index.search(query_embedding, payload["k"])
        payload["search_ids"] = ids
        payload["distances"] = distances
        return payload


class _GraphRetrievalUnit(ProcessingUnit):
    def __init__(self, graph: GraphDBAdapter) -> None:
        self._graph = graph

    def process(self, payload: dict, /) -> dict:
        ids = payload["search_ids"]
        table = payload["table_name"]
        rows = self._graph.execute(
            f"MATCH (n:{table}) WHERE n.id IN $ids RETURN n.*",
            {"ids": ids},
        )
        payload["results"] = rows
        return payload


class _QueryEmbedStage(Stage):
    def __init__(self, embedder: EmbeddingAdapter) -> None:
        super().__init__("query_embed", [_QueryEmbedUnit(embedder)])

    def execute(self, payload: dict, /) -> dict:
        for unit in self.units:
            payload = unit.process(payload)
        return payload


class _VectorSearchStage(Stage):
    def __init__(self, vector_index: VectorIndexAdapter) -> None:
        super().__init__("vector_search", [_VectorSearchUnit(vector_index)])

    def execute(self, payload: dict, /) -> dict:
        for unit in self.units:
            payload = unit.process(payload)
        return payload


class _GraphRetrievalStage(Stage):
    def __init__(self, graph: GraphDBAdapter) -> None:
        super().__init__("graph_retrieval", [_GraphRetrievalUnit(graph)])

    def execute(self, payload: dict, /) -> dict:
        for unit in self.units:
            payload = unit.process(payload)
        return payload
