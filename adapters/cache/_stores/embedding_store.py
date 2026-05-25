from __future__ import annotations

import json
import math
import os
from typing import Any

import numpy as np

from adapters.cache._models import EmbeddingCacheEntry


_BYTES_PER_VECTOR = 384 * 4
_OVERHEAD_PER_ENTRY = 512


class EmbeddingCacheStore:
    def __init__(self, max_memory_mb: int = 512) -> None:
        self._cache: dict[tuple[str, str], EmbeddingCacheEntry] = {}
        self._lru_order: list[tuple[str, str]] = []
        self._max_memory_bytes: int = max_memory_mb * 1024 * 1024
        self._hit_count: int = 0
        self._miss_count: int = 0

    def _touch(self, key: tuple[str, str]) -> None:
        if key in self._cache:
            self._cache[key].access_count += 1
        try:
            self._lru_order.remove(key)
        except ValueError:
            pass
        self._lru_order.append(key)

    def has(self, content_hash: str, model_name: str) -> bool:
        key = (content_hash, model_name)
        result = key in self._cache
        if result:
            self._hit_count += 1
        else:
            self._miss_count += 1
        return result

    def get(self, content_hash: str, model_name: str) -> list[float] | None:
        key = (content_hash, model_name)
        entry = self._cache.get(key)
        if entry is not None:
            self._hit_count += 1
            self._touch(key)
            return entry.vector
        self._miss_count += 1
        return None

    def put(self, content_hash: str, model_name: str, vector: list[float]) -> None:
        key = (content_hash, model_name)
        now = __import__("time").time()
        if key in self._cache:
            self._cache[key].vector = vector
            self._cache[key].created_at = now
            self._touch(key)
            return
        entry = EmbeddingCacheEntry(
            content_hash=content_hash,
            model_name=model_name,
            vector=vector,
            created_at=now,
            access_count=1,
        )
        self._cache[key] = entry
        self._lru_order.append(key)

    def put_batch(self, entries: list[EmbeddingCacheEntry]) -> None:
        for entry in entries:
            self.put(entry.content_hash, entry.model_name, entry.vector)

    def find_similar(self, query_vector: list[float], threshold: float, k: int) -> list[tuple[str, float]]:
        if not self._cache:
            return []
        q = np.asarray(query_vector, dtype=np.float32)
        q_norm = np.linalg.norm(q)
        if q_norm == 0:
            return []
        q = q / q_norm
        results: list[tuple[str, float]] = []
        for key, entry in self._cache.items():
            v = np.asarray(entry.vector, dtype=np.float32)
            v_norm = np.linalg.norm(v)
            if v_norm == 0:
                continue
            sim = float(np.dot(q, v / v_norm))
            if sim >= threshold:
                results.append((key[0], sim))
        results.sort(key=lambda x: x[1], reverse=True)
        return results[:k]

    def clear(self) -> None:
        self._cache.clear()
        self._lru_order.clear()
        self._hit_count = 0
        self._miss_count = 0

    def save(self, path: str) -> None:
        os.makedirs(path, exist_ok=True)
        keys = list(self._cache.keys())
        if not keys:
            np.save(os.path.join(path, "vectors.npy"), np.empty((0, 384), dtype=np.float32))
            with open(os.path.join(path, "meta.json"), "w") as f:
                json.dump([], f)
            return
        vectors = np.array([self._cache[k].vector for k in keys], dtype=np.float32)
        meta = [
            {
                "content_hash": k[0],
                "model_name": k[1],
                "created_at": self._cache[k].created_at,
                "access_count": self._cache[k].access_count,
            }
            for k in keys
        ]
        np.save(os.path.join(path, "vectors.npy"), vectors)
        with open(os.path.join(path, "meta.json"), "w") as f:
            json.dump(meta, f)

    def load(self, path: str) -> None:
        self.clear()
        vectors_path = os.path.join(path, "vectors.npy")
        meta_path = os.path.join(path, "meta.json")
        if not os.path.exists(vectors_path) or not os.path.exists(meta_path):
            return
        vectors: np.ndarray = np.load(vectors_path)
        with open(meta_path) as f:
            meta: list[dict] = json.load(f)
        if len(vectors) != len(meta):
            return
        for i, m in enumerate(meta):
            key = (m["content_hash"], m["model_name"])
            entry = EmbeddingCacheEntry(
                content_hash=m["content_hash"],
                model_name=m["model_name"],
                vector=vectors[i].tolist(),
                created_at=m["created_at"],
                access_count=m.get("access_count", 0),
            )
            self._cache[key] = entry
            self._lru_order.append(key)

    @property
    def memory_usage_bytes(self) -> int:
        return len(self._cache) * (_BYTES_PER_VECTOR + _OVERHEAD_PER_ENTRY)

    def evict_lru(self, target_bytes: int) -> int:
        evicted = 0
        while self.memory_usage_bytes > target_bytes and self._lru_order:
            oldest_key = self._lru_order.pop(0)
            self._cache.pop(oldest_key, None)
            evicted += 1
        return evicted

    def stats(self) -> dict[str, Any]:
        return {
            "size": len(self._cache),
            "hit_count": self._hit_count,
            "miss_count": self._miss_count,
            "memory_usage_bytes": self.memory_usage_bytes,
            "max_memory_bytes": self._max_memory_bytes,
        }
