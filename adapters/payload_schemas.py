from __future__ import annotations

from typing import Any, TypedDict


# ── Cache Stage Schemas ──

class CacheFilterInput(TypedDict, total=False):
    items: list[dict]
    path_artifacts: list[dict]


class CacheClassification(TypedDict, total=False):
    new: list[dict]
    active: list[dict]
    changed: list[dict]
    deleted: list[dict]
    unknown: list[dict]
    by_hash: dict[str, list[str]]


class PathArtifactDict(TypedDict, total=False):
    path_string: str
    artifact_type: str
    depth: int
    extension: str
    file_size: int
    modified_time: float
    parent_path: str | None
    is_dir: bool
    path_hash: str
    lifecycle_state: str


class PathToTaxonomyInput(TypedDict, total=False):
    path_artifacts: list[PathArtifactDict]
    entry_point_path: str


class PathToTaxonomyOutput(TypedDict, total=False):
    path_nodes_created: int
    path_nodes_updated: int
    path_taxonomy_metrics: dict[str, int]


class CacheFilterOutput(TypedDict, total=False):
    uncached_items: list[dict]
    cache_hits: int
    cache_filter_mode: str
    cache_classification: CacheClassification


# ── Git Stage Schemas ──

class GitGateOutput(TypedDict, total=False):
    git_availability: str
    git_mode: str
    git_skip_pipeline: bool
    git_commit: str
    cache_hits_total: int


class GitChangeDict(TypedDict, total=False):
    change_type: str
    path: str
    old_path: str
    similarity: int


class GitDiffOutput(TypedDict, total=False):
    git_changes: list[GitChangeDict]


# ── Global Keys ──

class Payload(TypedDict, total=False):
    source: str
    entry_point_path: str
    items: list[dict]
    path_artifacts: list[PathArtifactDict]
    path_count: int
    path_nodes_count: int
    path_taxonomy_metrics: dict[str, int]
    uncached_items: list[dict]
    cache_hits: int
    cache_filter_mode: str
    cache_classification: CacheClassification
    git_availability: str
    git_mode: str
    git_skip_pipeline: bool
    git_commit: str
    cache_hits_total: int
    git_changes: list[GitChangeDict]
    embeddings: Any
    artifacts: list[Any]
    query: str
    k: int


# ── Invariant Checks ──

INVARIANTS: list[tuple[str, callable]] = []

def register_invariant(name: str, check: callable) -> None:
    INVARIANTS.append((name, check))


def check_invariants(payload: dict) -> list[str]:
    errors: list[str] = []
    for name, check in INVARIANTS:
        try:
            result = check(payload)
            if result:
                errors.append(f"{name}: {result}")
        except Exception as e:
            errors.append(f"{name}: exception: {e}")
    return errors


# Default invariants
register_invariant("cache_hits_non_negative", lambda p: "" if p.get("cache_hits", 0) >= 0 else "cache_hits is negative")
register_invariant("cache_hits_total_non_negative", lambda p: "" if p.get("cache_hits_total", 0) >= 0 else "cache_hits_total is negative")
register_invariant("git_skip_pipeline_is_bool", lambda p: "" if isinstance(p.get("git_skip_pipeline", False), bool) else "git_skip_pipeline is not bool")
register_invariant("git_changes_is_list", lambda p: "" if "git_changes" not in p or isinstance(p["git_changes"], list) else "git_changes is not a list")
