from __future__ import annotations

from typing import Any

import faiss
import numpy as np
import numpy.typing as npt

from adapters.interfaces import VectorIndexAdapter


class FaissVectorIndexAdapter(VectorIndexAdapter):
    """Faiss-based vector index adapter supporting IP and L2 similarity."""

    def __init__(self, dimension: int, metric: str = "ip") -> None:
        if metric == "ip":
            inner = faiss.IndexFlatIP(dimension)
        elif metric == "l2":
            inner = faiss.IndexFlatL2(dimension)
        else:
            raise ValueError(f"Unsupported metric: {metric!r}; expected 'ip' or 'l2'")
        self.index: faiss.Index = faiss.IndexIDMap(inner)

    def add(self, vectors: np.ndarray, ids: list[int], /) -> None:
        self.index.add_with_ids(vectors, np.array(ids, dtype=np.int64))

    def remove(self, ids: list[int], /) -> None:
        if not ids:
            return
        self.index.remove_ids(np.array(ids, dtype=np.int64))

    def search(self, query: np.ndarray, k: int, /) -> tuple[list[int], list[float]]:
        distances, indices = self.index.search(query.reshape(1, -1), k)
        return indices[0].tolist(), distances[0].tolist()

    def save(self, path: str, /) -> None:
        faiss.write_index(self.index, path)

    def load(self, path: str, /) -> None:
        self.index = faiss.read_index(path)

    @property
    def size(self) -> int:
        return self.index.ntotal
