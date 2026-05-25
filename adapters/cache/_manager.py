from __future__ import annotations

import hashlib
import logging
import os
import uuid
from dataclasses import dataclass, field
from typing import Any

from adapters.interfaces import GraphDBAdapter
from adapters.cache._stores.node_store import NodeCacheStore
from adapters.cache._stores.hash_store import HashCacheStore
from adapters.cache._stores.embedding_store import EmbeddingCacheStore
from adapters.cache._stores.metadata_store import NodeMetadataCacheStore
from adapters.cache._stores.query_store import QueryCacheStore
from adapters.cache._stores.run_state_store import RunStateStore

logger = logging.getLogger(__name__)

_CACHE_SCHEMA_VERSION = 1


@dataclass
class CacheConfig:
    enabled: bool = True
    checkpoint_path: str = "./cache_checkpoint"
    embedding_cache_max_mb: int = 512
    query_cache_max_entries: int = 1000
    query_cache_default_ttl_seconds: int = 300
    node_cache_seed_on_init: bool = True
    persist_checkpoint_on_shutdown: bool = True
    filter_mode: str = "all"
    eviction_policy: str = "lru"
    node_metadata_cache_ttl_seconds: int = 3600


class CacheManager:
    """Central orchestrator for all cache stores."""

    def __init__(
        self,
        graph: GraphDBAdapter | None = None,
        config: CacheConfig | None = None,
        model_name: str = "",
    ) -> None:
        self.config = config or CacheConfig()
        self._graph: GraphDBAdapter | None = graph
        self._model_name: str = model_name

        self._nodes = NodeCacheStore()
        self._hashes = HashCacheStore()
        self._embeddings = EmbeddingCacheStore(
            max_memory_mb=self.config.embedding_cache_max_mb
        )
        self._metadata = NodeMetadataCacheStore()
        self._queries = QueryCacheStore(
            max_entries=self.config.query_cache_max_entries,
            default_ttl=self.config.query_cache_default_ttl_seconds,
            model_name=model_name,
        )
        self._run_state = RunStateStore()

        self._initialized: bool = False

    # ── Store accessors ──

    @property
    def nodes(self) -> NodeCacheStore:
        return self._nodes

    @property
    def hashes(self) -> HashCacheStore:
        return self._hashes

    @property
    def embeddings(self) -> EmbeddingCacheStore:
        return self._embeddings

    @property
    def metadata(self) -> NodeMetadataCacheStore:
        return self._metadata

    @property
    def queries(self) -> QueryCacheStore:
        return self._queries

    @property
    def run_state(self) -> RunStateStore:
        return self._run_state

    # ── Lifecycle ──

    def initialize(self, mode: str = "incremental") -> None:
        if mode == "recreate":
            self.clear()
        elif mode == "incremental":
            self.load_checkpoint()

        if self.config.node_cache_seed_on_init and self._graph is not None:
            node_count = self._nodes.seed_from_kuzu(self._graph)
            self._metadata.rebuild_from(self._nodes)
            logger.info("Cache seeded: %d nodes, %d metadata entries", node_count, self._metadata.size())

        self._initialized = True

    def refresh(self, categories: list[str] | None = None) -> None:
        if categories is None or "nodes" in categories:
            if self._graph is not None:
                self._nodes.seed_from_kuzu(self._graph)
                self._metadata.rebuild_from(self._nodes)

    def clear(self, categories: list[str] | None = None) -> None:
        stores = {
            "nodes": self._nodes,
            "hashes": self._hashes,
            "embeddings": self._embeddings,
            "metadata": self._metadata,
            "queries": self._queries,
            "run_state": self._run_state,
        }
        if categories is None:
            for store in stores.values():
                store.clear()
        else:
            for cat in categories:
                if cat in stores:
                    stores[cat].clear()

    def save_checkpoint(self, path: str | None = None) -> None:
        cp = path or self.config.checkpoint_path
        os.makedirs(cp, exist_ok=True)
        with open(os.path.join(cp, "VERSION"), "w") as f:
            f.write(str(_CACHE_SCHEMA_VERSION))
        self._embeddings.save(cp)
        self._queries.save(cp)
        self._hashes.save(cp)
        self._run_state.save_checkpoint(cp)
        self._nodes.save(cp)
        self._metadata.save(cp)

    def load_checkpoint(self, path: str | None = None) -> None:
        cp = path or self.config.checkpoint_path
        version_path = os.path.join(cp, "VERSION")
        if not os.path.exists(version_path):
            return
        with open(version_path) as f:
            stored_version = int(f.read().strip())
        if stored_version != _CACHE_SCHEMA_VERSION:
            return
        self._embeddings.load(cp)
        self._queries.load(cp)
        self._hashes.load(cp)
        self._run_state.load_checkpoint(cp)
        self._nodes.load(cp)
        self._metadata.load(cp)

    def invalidate(self, category: str, key: str) -> None:
        if category == "nodes":
            self._nodes.remove_node(key)
        elif category == "hashes":
            self._hashes.remove_by_path(key)
        elif category == "queries":
            self._queries.invalidate(key)

    def flush_renames(self) -> int:
        """Write all cached rename/cascade changes to Kuzu.

        For each cache entry with lifecycle_state == "renamed":
          1. Update the (:Path) node's path_str, path_hash, absolute_path
          2. Update the corresponding (:Folder) or (:File) node's path_hash
          3. Update the cache entry's path_hash to match Kuzu

        Returns the number of entries flushed.
        """
        if self._graph is None:
            return 0

        flushed = 0
        for entry in list(self._nodes._nodes.values()):
            if entry.lifecycle_state != "renamed":
                continue
            if not entry.absolute_path or not entry.uuid:
                continue

            new_path = entry.absolute_path.replace("\\", "/")
            new_ph = hashlib.sha256(new_path.lower().encode()).hexdigest()

            # 1. Update Path node (matched by entry.uuid — the original Kuzu Path node ID)
            try:
                self._graph.update_node("Path", entry.uuid, {
                    "path_str": new_path,
                    "path_hash": new_ph,
                    "absolute_path": new_path,
                })
            except RuntimeError:
                logger.warning("flush_renames: failed to update Path %s", entry.uuid)
                continue

            # 2. Update Folder/File node using the old-path_hash-derived ID
            if entry.previous_path and entry.node_type in ("folder", "file"):
                tbl = "Folder" if entry.node_type == "folder" else "File"
                old_ph = hashlib.sha256(
                    entry.previous_path.replace("\\", "/").lower().encode()
                ).hexdigest()
                fid = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{entry.node_type}:{old_ph}"))
                try:
                    self._graph.update_node(tbl, fid, {
                        "path_hash": new_ph,
                        "lifecycle_state": "renamed",
                    })
                except RuntimeError:
                    pass

            # 3. Update cache entry's path_hash so future lookups use the new hash
            entry.path_hash = new_ph

            flushed += 1

        if flushed:
            logger.info("flush_renames: flushed %d renamed entries to Kuzu", flushed)

        return flushed

    def set_model(self, model_name: str) -> None:
        """Change the active model — query cache is replaced (old keys won't match)."""
        self._model_name = model_name
        self._queries = QueryCacheStore(
            max_entries=self.config.query_cache_max_entries,
            default_ttl=self.config.query_cache_default_ttl_seconds,
            model_name=model_name,
        )

    def stats(self) -> dict[str, Any]:
        result: dict[str, Any] = {"initialized": self._initialized}
        for name, store in [
            ("nodes", self._nodes),
            ("hashes", self._hashes),
            ("embeddings", self._embeddings),
            ("metadata", self._metadata),
            ("queries", self._queries),
            ("run_state", self._run_state),
        ]:
            try:
                result[name] = store.stats()
            except (AttributeError, TypeError):
                result[name] = {"size": store.size() if hasattr(store, "size") else "?"}
        return result
