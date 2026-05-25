from __future__ import annotations

import json
import os
from dataclasses import asdict
from typing import Any

from adapters.cache._models import HashCacheEntry


class HashCacheStore:
    def __init__(self) -> None:
        self._by_path_hash: dict[str, HashCacheEntry] = {}
        self._by_content_hash: dict[str, list[HashCacheEntry]] = {}
        self._hit_count: int = 0
        self._miss_count: int = 0

    def has_content_hash(self, content_hash: str) -> bool:
        result = content_hash in self._by_content_hash
        if result:
            self._hit_count += 1
        else:
            self._miss_count += 1
        return result

    def has_path_hash(self, path_hash: str) -> bool:
        result = path_hash in self._by_path_hash
        if result:
            self._hit_count += 1
        else:
            self._miss_count += 1
        return result

    def get_by_path_hash(self, path_hash: str) -> HashCacheEntry | None:
        entry = self._by_path_hash.get(path_hash)
        if entry is not None:
            self._hit_count += 1
        else:
            self._miss_count += 1
        return entry

    def get_by_content_hash(self, content_hash: str) -> list[HashCacheEntry]:
        entries = self._by_content_hash.get(content_hash, [])
        if entries:
            self._hit_count += 1
        else:
            self._miss_count += 1
        return entries

    def put(self, entry: HashCacheEntry) -> None:
        self._by_path_hash[entry.path_hash] = entry
        if entry.content_hash not in self._by_content_hash:
            self._by_content_hash[entry.content_hash] = []
        if entry not in self._by_content_hash[entry.content_hash]:
            self._by_content_hash[entry.content_hash].append(entry)

    def put_batch(self, entries: list[HashCacheEntry]) -> None:
        for entry in entries:
            self.put(entry)

    def remove_by_path(self, path_hash: str) -> None:
        entry = self._by_path_hash.pop(path_hash, None)
        if entry is None:
            return
        content_list = self._by_content_hash.get(entry.content_hash, [])
        if entry in content_list:
            content_list.remove(entry)
        if not content_list:
            self._by_content_hash.pop(entry.content_hash, None)

    def clear(self) -> None:
        self._by_path_hash.clear()
        self._by_content_hash.clear()
        self._hit_count = 0
        self._miss_count = 0

    def stats(self) -> dict[str, Any]:
        return {
            "size": len(self._by_path_hash),
            "hit_count": self._hit_count,
            "miss_count": self._miss_count,
        }

    def save(self, path: str) -> None:
        os.makedirs(path, exist_ok=True)
        data = [asdict(entry) for entry in self._by_path_hash.values()]
        with open(os.path.join(path, "hash_cache.json"), "w") as f:
            json.dump(data, f)

    def load(self, path: str) -> None:
        filepath = os.path.join(path, "hash_cache.json")
        if not os.path.exists(filepath):
            return
        with open(filepath) as f:
            data = json.load(f)
        for entry_data in data:
            entry = HashCacheEntry(**entry_data)
            self.put(entry)
