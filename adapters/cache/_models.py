from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class NodeCacheEntry:
    """Cache entry for any node type.

    Fields mapped from LifecycleNodeState enum (adapters/stages/taxonomy_diff.py):
        lifecycle_state: str — one of "created", "active", "updated", "renamed", "deprecated", "deleted"

    node_type carries taxonomy/core.py NodeType values: "path", "folder", "file", "layer", "class", etc.
    """
    uuid: str
    name: str
    node_type: str
    domain: str
    status: str
    description: str
    source_file: str
    absolute_path: str | None = None
    relative_path: str | None = None
    lifecycle_state: str = "active"
    metadata: dict[str, Any] = field(default_factory=dict)
    parent_id: str | None = None
    path_hash: str = ""
    previous_path: str | None = None
    embedding_id: str | None = None
    children: list[str] = field(default_factory=list)
    last_synced: float = 0.0


@dataclass
class HashCacheEntry:
    path_hash: str
    content_hash: str
    file_path: str
    last_verified: float
    content_size: int = 0
    encoding: str | None = None


@dataclass
class EmbeddingCacheEntry:
    content_hash: str
    model_name: str
    vector: list[float]
    created_at: float
    access_count: int = 0


@dataclass
class QueryCacheEntry:
    query_key: str
    result: list[dict[str, Any]]
    created_at: float
    ttl_seconds: int = 300
    hit_count: int = 0
    model_name: str = ""


@dataclass
class RunStateEntry:
    pipeline_name: str
    started_at: float
    completed_at: float | None
    status: str
    mode: str
    nodes_created: int
    nodes_updated: int
    nodes_deleted: int
    errors: list[str] = field(default_factory=list)
    metadata: dict[str, str] = field(default_factory=dict)
    run_id: str = ""
    items_processed: int = 0
    edges_created: int = 0
