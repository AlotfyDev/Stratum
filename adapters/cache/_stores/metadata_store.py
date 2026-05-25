from __future__ import annotations

import json
import os
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from adapters.cache._stores.node_store import NodeCacheStore


class NodeMetadataCacheStore:
    def __init__(self) -> None:
        self._path_to_uuid: dict[str, str] = {}
        self._uuid_to_name: dict[str, str] = {}
        self._uuid_to_type: dict[str, str] = {}
        self._uuid_to_path: dict[str, str] = {}
        self._type_to_uuids: dict[str, list[str]] = {}
        self._hit_count: int = 0
        self._miss_count: int = 0

    def get_uuid_by_path(self, absolute_path: str) -> str | None:
        uuid = self._path_to_uuid.get(absolute_path)
        if uuid is not None:
            self._hit_count += 1
        else:
            self._miss_count += 1
        return uuid

    def get_name_by_uuid(self, uuid: str) -> str | None:
        name = self._uuid_to_name.get(uuid)
        if name is not None:
            self._hit_count += 1
        else:
            self._miss_count += 1
        return name

    def get_uuids_by_type(self, node_type: str) -> list[str]:
        uuids = self._type_to_uuids.get(node_type, [])
        if uuids:
            self._hit_count += 1
        else:
            self._miss_count += 1
        return uuids

    def get_type_by_uuid(self, uuid: str) -> str | None:
        node_type = self._uuid_to_type.get(uuid)
        if node_type is not None:
            self._hit_count += 1
        else:
            self._miss_count += 1
        return node_type

    def put(self, uuid: str, name: str, node_type: str, absolute_path: str | None = None) -> None:
        self._uuid_to_name[uuid] = name
        self._uuid_to_type[uuid] = node_type
        if absolute_path is not None:
            self._path_to_uuid[absolute_path] = uuid
            self._uuid_to_path[uuid] = absolute_path
        if node_type not in self._type_to_uuids:
            self._type_to_uuids[node_type] = []
        if uuid not in self._type_to_uuids[node_type]:
            self._type_to_uuids[node_type].append(uuid)

    def remove(self, uuid: str) -> None:
        self._uuid_to_name.pop(uuid, None)
        self._uuid_to_type.pop(uuid, None)
        path = self._uuid_to_path.pop(uuid, None)
        if path is not None:
            self._path_to_uuid.pop(path, None)
        node_type = self._uuid_to_type.get(uuid)
        if node_type is not None:
            type_list = self._type_to_uuids.get(node_type, [])
            if uuid in type_list:
                type_list.remove(uuid)

    def save(self, path: str) -> None:
        """Serialize metadata indexes to JSON under path (directory)."""
        data = {
            "path_to_uuid": dict(self._path_to_uuid),
            "uuid_to_name": dict(self._uuid_to_name),
            "uuid_to_type": dict(self._uuid_to_type),
            "uuid_to_path": dict(self._uuid_to_path),
            "type_to_uuids": {k: list(v) for k, v in self._type_to_uuids.items()},
            "hit_count": self._hit_count,
            "miss_count": self._miss_count,
        }
        with open(os.path.join(path, "node_metadata_cache.json"), "w", encoding="utf-8") as f:
            json.dump(data, f)

    def load(self, path: str) -> int:
        """Deserialize metadata indexes from JSON under path (directory), return count."""
        filepath = os.path.join(path, "node_metadata_cache.json")
        if not os.path.exists(filepath):
            return 0
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
        self._path_to_uuid = dict(data.get("path_to_uuid", {}))
        self._uuid_to_name = dict(data.get("uuid_to_name", {}))
        self._uuid_to_type = dict(data.get("uuid_to_type", {}))
        self._uuid_to_path = dict(data.get("uuid_to_path", {}))
        self._type_to_uuids = {k: list(v) for k, v in data.get("type_to_uuids", {}).items()}
        self._hit_count = data.get("hit_count", 0)
        self._miss_count = data.get("miss_count", 0)
        return len(self._uuid_to_name)

    def rebuild_from(self, node_store: NodeCacheStore) -> None:
        self.clear()
        for uuid, entry in node_store._nodes.items():
            self.put(uuid, entry.name, entry.node_type, entry.absolute_path)

    def clear(self) -> None:
        self._path_to_uuid.clear()
        self._uuid_to_name.clear()
        self._uuid_to_type.clear()
        self._uuid_to_path.clear()
        self._type_to_uuids.clear()
        self._hit_count = 0
        self._miss_count = 0

    def size(self) -> int:
        return len(self._uuid_to_name)

    def stats(self) -> dict[str, Any]:
        return {
            "size": self.size(),
            "hit_count": self._hit_count,
            "miss_count": self._miss_count,
            "path_index_size": len(self._path_to_uuid),
            "type_index_size": len(self._type_to_uuids),
        }
