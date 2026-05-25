"""Vector index stage — indexes embeddings into a vector index for similarity search."""

from __future__ import annotations

import hashlib
import logging

import numpy as np

from adapters.interfaces import VectorIndexAdapter
from adapters.pipeline import ProcessingUnit, Stage

logger = logging.getLogger(__name__)


class _VectorIndexUnit(ProcessingUnit):
    def __init__(self, vector_index: VectorIndexAdapter) -> None:
        self._vector_index = vector_index

    def process(self, payload: dict, /) -> dict:
        embeddings: np.ndarray = payload["embeddings"]
        if "artifacts" in payload:
            ids = [
                int(hashlib.sha256(f"{a.metadata.get('source_path','')}:{a.line_span}:{a.parser_name}".encode()).hexdigest(), 16) % (2**63 - 1)
                for a in payload["artifacts"]
            ]
        else:
            ids = [item["id"] for item in payload["items"]]

        if len(ids) > 0:
            try:
                self._vector_index.remove(ids)
                self._vector_index.add(embeddings, ids)
            except (RuntimeError, MemoryError, OSError) as e:
                logger.error("Vector index write failed: %s", e)
                raise
        return payload


class _VectorIndexStage(Stage):
    def __init__(self, vector_index: VectorIndexAdapter) -> None:
        super().__init__("vector_index", [_VectorIndexUnit(vector_index)])

    def execute(self, payload: dict, /) -> dict:
        for unit in self.units:
            payload = unit.process(payload)
        return payload
