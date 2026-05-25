from __future__ import annotations

import hashlib
import logging

import numpy as np

from adapters.interfaces import EmbeddingAdapter
from adapters.cache._stores.embedding_store import EmbeddingCacheStore

logger = logging.getLogger(__name__)


class CachedEmbeddingAdapter(EmbeddingAdapter):
    def __init__(self, inner: EmbeddingAdapter, cache: EmbeddingCacheStore) -> None:
        self._inner = inner
        self._cache = cache

    @property
    def dimension(self) -> int:
        return self._inner.dimension

    @property
    def model_name(self) -> str:
        return self._inner.model_name

    def embed(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.empty((0, self.dimension), dtype=np.float32)

        model_name = self._inner.model_name
        results: list[np.ndarray | None] = [None] * len(texts)
        uncached_indices: list[int] = []
        uncached_texts: list[str] = []

        for i, text in enumerate(texts):
            content_hash = hashlib.sha256(text.encode()).hexdigest()
            cached = self._cache.get(content_hash, model_name)
            if cached is not None:
                results[i] = np.array(cached, dtype=np.float32)
            else:
                uncached_indices.append(i)
                uncached_texts.append(text)

        if uncached_texts:
            new_vectors = self._inner.embed(uncached_texts)
            for idx, vec in zip(uncached_indices, new_vectors):
                text = texts[idx]
                content_hash = hashlib.sha256(text.encode()).hexdigest()
                self._cache.put(content_hash, model_name, vec.tolist())
                results[idx] = vec

        return np.array(results, dtype=np.float32)

    def embed_query(self, text: str) -> np.ndarray:
        content_hash = hashlib.sha256(text.encode()).hexdigest()
        cached = self._cache.get(content_hash, self._inner.model_name)
        if cached is not None:
            return np.array(cached, dtype=np.float32)
        vec = self._inner.embed_query(text)
        self._cache.put(content_hash, self._inner.model_name, vec.tolist())
        return vec
