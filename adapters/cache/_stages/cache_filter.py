from __future__ import annotations

import hashlib
import logging
from typing import Any

from adapters.pipeline import ProcessingUnit, Stage
from adapters.cache._manager import CacheManager
from adapters.cache._stores.node_store import _normalize_path

logger = logging.getLogger(__name__)


def _compute_path_hash(path: str) -> str:
    """Consistent path hash — normalizes before hashing."""
    normalized = path.replace("\\", "/").lower()
    return hashlib.sha256(normalized.encode()).hexdigest()


class _CacheFilterUnit(ProcessingUnit):
    def __init__(
        self,
        cache_manager: CacheManager,
        filter_mode: str = "all",
    ) -> None:
        self._cache = cache_manager
        self._mode = filter_mode

    def classify_paths(self, scanned_paths: set[str]) -> dict:
        """Classify scanned paths against cached state using set operations.

        Returns:
            new: paths in scan but not in cache
            active: paths in both scan and cache
            deleted: paths in cache but not in scan
            unknown: paths in cache taxonomy but not in path index
        """
        stored_paths = self._cache.nodes.get_all_paths()
        norm_scanned = {_normalize_path(p) for p in scanned_paths}

        active_norm = norm_scanned & stored_paths
        new_norm = norm_scanned - stored_paths
        deleted_norm = stored_paths - norm_scanned

        # Build a reverse map: normalized path -> original path
        norm_to_original: dict[str, str] = {}
        for p in scanned_paths:
            norm_to_original.setdefault(_normalize_path(p), p)

        return {
            "new": sorted(norm_to_original[p] for p in new_norm),
            "active": sorted(norm_to_original[p] for p in active_norm),
            "deleted": sorted(deleted_norm),
            "unknown": [],
        }

    def process(self, payload: dict, /) -> dict:
        items_raw: list = payload.get("items") or payload.get("path_artifacts", [])

        items: list[dict] = []
        for item in items_raw:
            if isinstance(item, dict):
                items.append(item)
            elif hasattr(item, "__dataclass_fields__"):
                items.append({f: getattr(item, f) for f in item.__dataclass_fields__})
            else:
                items.append(dict(item))

        scanned_paths: set[str] = set()
        path_map: dict[str, dict] = {}
        for item in items:
            path: str = item.get("path") or item.get("path_string", "")
            if path:
                scanned_paths.add(path)
                path_map[path] = item

        classification = self.classify_paths(scanned_paths)

        new_items: list[dict] = []
        active_items: list[dict] = []
        changed_items: list[dict] = []
        deleted_items: list[dict] = []
        unknown_items: list[dict] = []
        cache_hits = 0
        by_hash: dict[str, list[str]] = {}

        for path in classification["new"]:
            item = path_map[path]
            item["lifecycle_state"] = "created"
            content = item.get("content") or item.get("raw", "")
            if content:
                item["content_hash"] = hashlib.sha256(content.encode()).hexdigest()
            item["path_hash"] = _compute_path_hash(path)
            new_items.append(item)

        for path in classification["active"]:
            item = path_map[path]
            path_hash = _compute_path_hash(path)
            content = item.get("content") or item.get("raw", "")
            content_hash = hashlib.sha256(content.encode()).hexdigest() if content else ""

            item["path_hash"] = path_hash
            if content_hash:
                item["content_hash"] = content_hash

            is_cached = self._is_cached(path, path_hash, content_hash)

            if is_cached:
                item["lifecycle_state"] = "active"
                cache_hits += 1
            else:
                item["lifecycle_state"] = "modified"
                changed_items.append(item)

            if path_hash:
                by_hash.setdefault(path_hash, []).append(path)
            active_items.append(item)

        for path in classification["deleted"]:
            path_hash = _compute_path_hash(path)
            item: dict = {"path": path, "lifecycle_state": "deleted", "path_hash": path_hash}
            deleted_items.append(item)

        for path in classification["unknown"]:
            path_hash = _compute_path_hash(path)
            item = {"path": path, "lifecycle_state": "unknown", "path_hash": path_hash}
            unknown_items.append(item)

        payload["cache_classification"] = {
            "new": new_items,
            "active": active_items,
            "changed": changed_items,
            "deleted": deleted_items,
            "unknown": unknown_items,
            "by_hash": by_hash,
        }
        payload["uncached_items"] = new_items + changed_items
        payload["cache_hits"] = cache_hits
        payload["cache_filter_mode"] = self._mode

        log_parts = []
        if new_items:
            log_parts.append(f"{len(new_items)} new")
        if changed_items:
            log_parts.append(f"{len(changed_items)} modified")
        if cache_hits:
            log_parts.append(f"{cache_hits} cached")
        if deleted_items:
            log_parts.append(f"{len(deleted_items)} deleted")
        if unknown_items:
            log_parts.append(f"{len(unknown_items)} unknown")
        if log_parts:
            logger.info("Cache filter: %s", ", ".join(log_parts))

        return payload

    def _is_cached(self, path: str, path_hash: str, content_hash: str) -> bool:
        mode = self._mode

        if mode in ("all", "nodes"):
            cached_node = self._cache.nodes.get_node_by_path(path)
            if cached_node is None:
                return False
            if mode == "nodes" or not content_hash:
                return True

        if mode in ("all", "hashes"):
            if not content_hash:
                return True
            cached_hash = self._cache.hashes.get_by_path_hash(path_hash)
            if cached_hash is None or cached_hash.content_hash != content_hash:
                return False
            if mode == "hashes":
                return True

        if mode in ("all", "embeddings"):
            if not content_hash:
                return True
            if not self._cache.embeddings.has(content_hash, "e5-small"):
                return False
            if mode == "embeddings":
                return True

        return True


class CacheFilterStage(Stage):
    def __init__(
        self,
        cache_manager: CacheManager,
        filter_mode: str = "all",
    ) -> None:
        super().__init__("cache_filter", [_CacheFilterUnit(cache_manager, filter_mode)])

    def execute(self, payload: dict, /) -> dict:
        for unit in self.units:
            payload = unit.process(payload)
        return payload
