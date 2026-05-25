"""Embed stage — embeds text content into vector representations."""

from __future__ import annotations

import logging

import numpy as np

from adapters.interfaces import EmbeddingAdapter
from adapters.pipeline import ProcessingUnit, Stage

logger = logging.getLogger(__name__)


class _EmbedUnit(ProcessingUnit):
    def __init__(self, embedder: EmbeddingAdapter) -> None:
        self._embedder = embedder

    def process(self, payload: dict, /) -> dict:
        if "artifacts" in payload:
            texts = [a.content for a in payload["artifacts"]]
        else:
            texts = [item["text"] for item in payload["items"]]
        if not texts:
            payload["embeddings"] = np.empty((0, self._embedder.dimension))
            return payload
        try:
            payload["embeddings"] = self._embedder.embed(texts)
        except (RuntimeError, ValueError, MemoryError) as e:
            logger.error("Embedding failed: %s", e)
            raise
        return payload


class _EmbedStage(Stage):
    def __init__(self, embedder: EmbeddingAdapter) -> None:
        super().__init__("embed", [_EmbedUnit(embedder)])

    def execute(self, payload: dict, /) -> dict:
        for unit in self.units:
            payload = unit.process(payload)
        return payload
