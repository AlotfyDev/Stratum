from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict
from typing import TYPE_CHECKING, Any

from adapters.cache._models import NodeCacheEntry

if TYPE_CHECKING:
    from adapters.interfaces import GraphDBAdapter

logger = logging.getLogger(__name__)


def _normalize_path(path: str) -> str:
    normalized = path.replace("\\", "/").rstrip("/")
    if normalized == "":
        normalized = "/"
    return normalized.lower()


def _strip_alias(row: dict) -> dict[str, Any]:
    """Strip Kuzu alias prefix (e.g. 'n.id' -> 'id') from RETURN n.* results."""
    return {k.split(".", 1)[-1]: v for k, v in row.items()}


_PathLikeTypes = ("path", "folder", "file", "layer")


class NodeCacheStore:
    def __init__(self) -> None:
        self._nodes: dict[str, NodeCacheEntry] = {}
        self.by_path: dict[str, str] = {}
        self.by_type: dict[str, list[str]] = {}
        self._hit_count: int = 0
        self._miss_count: int = 0

    def get_node(self, uuid: str) -> NodeCacheEntry | None:
        entry = self._nodes.get(uuid)
        if entry is not None:
            self._hit_count += 1
        else:
            self._miss_count += 1
        return entry

    def get_node_by_path(self, absolute_path: str) -> NodeCacheEntry | None:
        uuid = self.by_path.get(_normalize_path(absolute_path))
        if uuid is None:
            self._miss_count += 1
            return None
        entry = self._nodes.get(uuid)
        if entry is not None:
            self._hit_count += 1
        else:
            self._miss_count += 1
        return entry

    def get_nodes_by_type(self, node_type: str) -> list[NodeCacheEntry]:
        uuids = self.by_type.get(node_type, [])
        entries = [self._nodes[u] for u in uuids if u in self._nodes]
        self._hit_count += len(entries)
        self._miss_count += len(uuids) - len(entries)
        return entries

    def put_node(self, node: NodeCacheEntry) -> None:
        self._nodes[node.uuid] = node
        if node.absolute_path is not None and node.node_type in _PathLikeTypes:
            self.by_path[_normalize_path(node.absolute_path)] = node.uuid
        if node.node_type not in self.by_type:
            self.by_type[node.node_type] = []
        if node.uuid not in self.by_type[node.node_type]:
            self.by_type[node.node_type].append(node.uuid)
        if node.path_hash:
            self.by_path[node.path_hash] = node.uuid

    def put_batch(self, nodes: list[NodeCacheEntry]) -> None:
        for node in nodes:
            self.put_node(node)

    def remove_node(self, uuid: str) -> None:
        entry = self._nodes.pop(uuid, None)
        if entry is None:
            return
        if entry.absolute_path is not None:
            norm = _normalize_path(entry.absolute_path)
            self.by_path.pop(norm, None)
        type_list = self.by_type.get(entry.node_type, [])
        if uuid in type_list:
            type_list.remove(uuid)

    def handle_rename(self, old_path: str, new_path: str) -> str | None:
        old_norm = _normalize_path(old_path)
        uuid = self.by_path.pop(old_norm, None)
        if uuid is None:
            return None
        new_norm = _normalize_path(new_path)
        self.by_path[new_norm] = uuid
        entry = self._nodes.get(uuid)
        if entry is not None:
            entry.previous_path = entry.absolute_path or old_path
            entry.absolute_path = new_path
            entry.lifecycle_state = "renamed"
        return uuid

    def cascade_rename(self, old_path: str, new_path: str) -> list[str]:
        updated: list[str] = []
        old_prefix = _normalize_path(old_path).rstrip("/") + "/"
        new_prefix = _normalize_path(new_path).rstrip("/") + "/"

        for child_norm, child_uuid in list(self.by_path.items()):
            if not child_norm.startswith(old_prefix):
                continue
            child_new_norm = new_prefix + child_norm[len(old_prefix):]
            self.by_path.pop(child_norm, None)
            self.by_path[child_new_norm] = child_uuid

            child_entry = self._nodes.get(child_uuid)
            if child_entry is not None:
                if child_entry.absolute_path:
                    old_abs = child_entry.absolute_path
                    tail = old_abs.replace("\\", "/")[len(old_path.rstrip("/\\").replace("\\", "/")):]
                    child_entry.previous_path = child_entry.absolute_path
                    child_entry.absolute_path = new_path.rstrip("/\\") + tail
                child_entry.lifecycle_state = "renamed"
                updated.append(child_uuid)

        return updated

    def size(self) -> int:
        return len(self._nodes)

    def clear(self) -> None:
        self._nodes.clear()
        self.by_path.clear()
        self.by_type.clear()
        self._hit_count = 0
        self._miss_count = 0

    def save(self, path: str) -> None:
        """Serialize all nodes to JSON under path (directory)."""
        data = {
            "nodes": {uid: asdict(entry) for uid, entry in self._nodes.items()},
            "by_path": dict(self.by_path),
            "by_type": {k: list(v) for k, v in self.by_type.items()},
            "hit_count": self._hit_count,
            "miss_count": self._miss_count,
        }
        with open(os.path.join(path, "nodes_cache.json"), "w", encoding="utf-8") as f:
            json.dump(data, f, default=str)

    def load(self, path: str) -> int:
        """Deserialize nodes from JSON under path (directory), return count."""
        filepath = os.path.join(path, "nodes_cache.json")
        if not os.path.exists(filepath):
            return 0
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
        nodes_data = data.get("nodes", {})
        for uid, entry_dict in nodes_data.items():
            entry = NodeCacheEntry(**entry_dict)
            self._nodes[uid] = entry
        self.by_path = {k: v for k, v in data.get("by_path", {}).items()}
        self.by_type = {k: list(v) for k, v in data.get("by_type", {}).items()}
        self._hit_count = data.get("hit_count", 0)
        self._miss_count = data.get("miss_count", 0)
        return len(nodes_data)

    def seed_from_kuzu(self, graph: GraphDBAdapter) -> int:
        count = 0

        # ── Step 1: Legacy TaxonomyNode table (architecture nodes) ──
        # Loaded first so new Path/Folder/File entries overwrite shared UUIDs.
        try:
            rows = [_strip_alias(r) for r in graph.execute("MATCH (n:TaxonomyNode) RETURN n.*")]
        except RuntimeError:
            rows = []

        for row in rows:
            uid = str(row.get("uuid", "") or "")
            if not uid:
                uid = str(row.get("id", ""))
                if not uid:
                    continue
            absolute_path = str(row["absolute_path"]) if row.get("absolute_path") else None
            if absolute_path is None:
                sf = str(row.get("source_file", ""))
                if sf:
                    absolute_path = sf
            entry = NodeCacheEntry(
                uuid=uid,
                name=str(row.get("name", "")),
                node_type=str(row.get("node_type", "concept")),
                domain=str(row.get("domain", "concept")),
                status=str(row.get("status", "planned")),
                description=str(row.get("description", "")),
                source_file=str(row.get("source_file", "")),
                absolute_path=absolute_path,
                relative_path=str(row["relative_path"]) if row.get("relative_path") else None,
                lifecycle_state=str(row.get("lifecycle_state", "active")),
                parent_id=row.get("parent_id"),
                path_hash=row.get("path_hash", ""),
                embedding_id=row.get("embedding_id"),
                last_synced=__import__("time").time(),
            )
            entry.metadata = {
                k: row[k] for k in ("depth", "extension", "path_hash", "file_size", "is_dir", "artifact_type", "parent_path", "modified_time")
                if k in row
            }
            self.put_node(entry)
            count += 1

        # ── Step 2: New Path/Folder/File tables (overwrite legacy for same UUID) ──
        try:
            path_rows = [_strip_alias(r) for r in graph.execute("MATCH (p:Path) RETURN p.*")]
            folder_rows = [_strip_alias(r) for r in graph.execute("MATCH (f:Folder) RETURN f.*")]
            file_rows = [_strip_alias(r) for r in graph.execute("MATCH (f:File) RETURN f.*")]

            paths_by_hash: dict[str, dict] = {}
            for row in path_rows:
                h = str(row.get("path_hash", ""))
                if h:
                    paths_by_hash[h] = row

            folders_by_hash: dict[str, dict] = {}
            for row in folder_rows:
                h = row.get("path_hash", "")
                if h:
                    folders_by_hash[h] = row

            files_by_hash: dict[str, dict] = {}
            for row in file_rows:
                h = row.get("path_hash", "")
                if h:
                    files_by_hash[h] = row

            all_hashes = set(paths_by_hash.keys()) | set(folders_by_hash.keys()) | set(files_by_hash.keys())

            for path_hash_key in all_hashes:
                path_row = paths_by_hash.get(path_hash_key)
                folder_row = folders_by_hash.get(path_hash_key)
                file_row = files_by_hash.get(path_hash_key)

                if path_row:
                    uid = str(path_row.get("id", ""))
                    abs_path = str(path_row.get("absolute_path", ""))
                    rel_path = str(path_row.get("relative_path", "")) or None
                    depth = path_row.get("depth", 0)
                elif folder_row:
                    uid = str(folder_row.get("id", ""))
                    abs_path = ""
                    rel_path = None
                    depth = 0
                elif file_row:
                    uid = str(file_row.get("id", ""))
                    abs_path = ""
                    rel_path = None
                    depth = 0
                else:
                    continue

                if folder_row:
                    node_type = "folder"
                    name = str(folder_row.get("name", ""))
                    ls = str(folder_row.get("lifecycle_state", "active"))
                    src = abs_path or ""
                elif file_row:
                    node_type = "file"
                    name = str(file_row.get("name", ""))
                    ls = str(file_row.get("lifecycle_state", "active"))
                    src = abs_path or ""
                else:
                    node_type = "path"
                    name = str(path_row.get("path_str", ""))
                    ls = "active"
                    src = abs_path

                entry = NodeCacheEntry(
                    uuid=uid,
                    name=name,
                    node_type=node_type,
                    domain="entity",
                    status="documented",
                    description="",
                    source_file=src,
                    absolute_path=abs_path or None,
                    relative_path=rel_path,
                    lifecycle_state=ls,
                    path_hash=str(path_hash_key or ""),
                    last_synced=__import__("time").time(),
                )
                entry.metadata = {
                    "depth": depth,
                    "path_hash": path_hash_key or "",
                }
                self.put_node(entry)
                count += 1

        except RuntimeError as exc:
            logger.debug("New Path/Folder/File tables not available: %s", exc)

        return count

    def get_all_paths(self) -> set[str]:
        """Return all normalized paths tracked in the path index."""
        return set(self.by_path.keys())

    def stats(self) -> dict[str, Any]:
        return {
            "size": self.size(),
            "hit_count": self._hit_count,
            "miss_count": self._miss_count,
        }
