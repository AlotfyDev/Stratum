from __future__ import annotations

import json
import os
import time
from dataclasses import asdict
from typing import Any

from adapters.cache._models import QueryCacheEntry


class QueryCacheStore:
    def __init__(self, max_entries: int = 1000, default_ttl: int = 300, model_name: str = "") -> None:
        self._cache: dict[str, QueryCacheEntry] = {}
        self._max_entries: int = max_entries
        self._default_ttl: int = default_ttl
        self._model_name: str = model_name
        self._hit_count: int = 0
        self._miss_count: int = 0

    def _make_key(self, query_key: str) -> str:
        return f"{self._model_name}:{query_key}" if self._model_name else query_key

    def get(self, query_key: str) -> QueryCacheEntry | None:
        entry = self._cache.get(self._make_key(query_key))
        if entry is not None:
            if entry.created_at + entry.ttl_seconds > time.time():
                entry.hit_count += 1
                self._hit_count += 1
                return entry
            del self._cache[self._make_key(query_key)]
        self._miss_count += 1
        return None

    def put(self, entry: QueryCacheEntry) -> None:
        key = self._make_key(entry.query_key)
        if len(self._cache) >= self._max_entries:
            self.prune_expired()
        if len(self._cache) >= self._max_entries:
            oldest_key = min(self._cache.keys(), key=lambda k: self._cache[k].created_at)
            del self._cache[oldest_key]
        self._cache[key] = entry

    def invalidate(self, query_key: str) -> None:
        self._cache.pop(self._make_key(query_key), None)

    def invalidate_all(self) -> None:
        self._cache.clear()

    def clear(self) -> None:
        self._cache.clear()
        self._hit_count = 0
        self._miss_count = 0

    def prune_expired(self) -> int:
        now = time.time()
        expired = [k for k, v in self._cache.items() if v.created_at + v.ttl_seconds <= now]
        for k in expired:
            del self._cache[k]
        return len(expired)

    def stats(self) -> dict[str, Any]:
        return {
            "size": len(self._cache),
            "hit_count": self._hit_count,
            "miss_count": self._miss_count,
            "max_entries": self._max_entries,
            "default_ttl": self._default_ttl,
            "model_name": self._model_name,
        }

    def save(self, path: str) -> None:
        os.makedirs(path, exist_ok=True)
        data = [asdict(entry) for entry in self._cache.values()]
        with open(os.path.join(path, "query_cache.json"), "w") as f:
            json.dump(data, f)

    def load(self, path: str) -> None:
        filepath = os.path.join(path, "query_cache.json")
        if not os.path.exists(filepath):
            return
        with open(filepath) as f:
            data = json.load(f)
        for entry_data in data:
            entry = QueryCacheEntry(**entry_data)
            self._cache[self._make_key(entry.query_key)] = entry
