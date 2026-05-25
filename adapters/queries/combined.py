"""
Combined Query — hybrid Cypher + Semantic search with 3 merge modes.

P-21: Final query interface combining structural (Cypher) and 
semantic (vector embedding) searches into a unified result set.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Literal

import numpy as np

from adapters.interfaces import EmbeddingAdapter, GraphDBAdapter, VectorIndexAdapter

logger = logging.getLogger(__name__)

MergeMode = Literal["intersect", "union", "rank"]


@dataclass
class CombinedQueryResult:
    """A single result from a combined query."""
    node_id: str
    node_type: str = "File"
    name: str = ""
    path: str = ""
    semantic_score: float = 0.0
    cypher_match: bool = False
    semantic_match: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)


class CombinedQuery:
    """
    Combined structural + semantic query interface.

    Query strategies (merge_modes):
        intersect: Only return nodes that match BOTH Cypher and semantic
        union: Return all nodes from either Cypher or semantic (deduplicated)
        rank: Use Cypher for candidate set, semantic for ranking/sorting
    """

    def __init__(self, graph: GraphDBAdapter, vector_index: VectorIndexAdapter,
                 embedder: EmbeddingAdapter):
        self._graph = graph
        self._index = vector_index
        self._embedder = embedder

    def query(self, cypher: str | None = None, semantic: str | None = None,
              merge_mode: MergeMode = "intersect", limit: int = 20,
              cypher_params: dict | None = None) -> list[CombinedQueryResult]:
        cypher_ids: set[str] = set()
        cypher_results: list[dict] = []
        semantic_scores: dict[str, float] = {}

        if cypher:
            try:
                rows = self._graph.execute(cypher, cypher_params or {}) or []
                for row in rows:
                    id_val = (row.get("id") or row.get("node_id") or
                              row.get("nid") or row.get("fid") or
                              row.get("cid") or next(iter(row.values()), None))
                    if id_val:
                        sid = str(id_val)
                        cypher_ids.add(sid)
                        cypher_results.append({k: str(v) if not isinstance(v, (int, float, bool)) else v
                                               for k, v in row.items()})
            except Exception as e:
                logger.error("Cypher query failed: %s", e)

        if semantic:
            try:
                vector = self._embedder.embed([semantic])[0]
                raw_indices, raw_distances = self._index.search(np.array([vector]), limit * 2)

                # Handle both 2D arrays (native FAISS) and 1D lists (FaissVectorIndexAdapter)
                if raw_indices and isinstance(raw_indices[0], (list, np.ndarray)):
                    indices_list = raw_indices[0]
                    distances_list = raw_distances[0]
                else:
                    indices_list = raw_indices
                    distances_list = raw_distances

                max_dist = max(distances_list) if distances_list else 1.0
                min_dist = min(distances_list) if distances_list else 0.0
                dist_range = max_dist - min_dist if max_dist != min_dist else 1.0

                for i, idx in enumerate(indices_list):
                    if idx < 0:
                        continue
                    raw_dist = distances_list[i]
                    score = 1.0 - ((raw_dist - min_dist) / dist_range)
                    semantic_scores[str(idx)] = score
            except Exception as e:
                logger.error("Semantic search failed: %s", e)

        if merge_mode == "intersect":
            merged = self._merge_intersect(cypher_ids, semantic_scores, cypher_results, limit)
        elif merge_mode == "union":
            merged = self._merge_union(cypher_ids, semantic_scores, cypher_results, limit)
        elif merge_mode == "rank":
            merged = self._merge_rank(cypher_ids, semantic_scores, cypher_results, limit)
        else:
            raise ValueError(f"Unknown merge_mode: {merge_mode}")

        self._enrich_results(merged)

        return merged[:limit]

    def _merge_intersect(self, cypher_ids: set[str], semantic_scores: dict[str, float],
                         cypher_results: list[dict], limit: int) -> list[CombinedQueryResult]:
        common = cypher_ids & set(semantic_scores.keys())
        results = []
        for rid in common:
            results.append(CombinedQueryResult(
                node_id=rid,
                node_type=self._infer_node_type(rid, cypher_results),
                semantic_score=semantic_scores.get(rid, 0.0),
                cypher_match=True,
                semantic_match=True,
            ))
        results.sort(key=lambda r: r.semantic_score, reverse=True)
        return results

    def _merge_union(self, cypher_ids: set[str], semantic_scores: dict[str, float],
                     cypher_results: list[dict], limit: int) -> list[CombinedQueryResult]:
        seen: set[str] = set()
        results = []
        for rid, score in sorted(semantic_scores.items(), key=lambda x: x[1], reverse=True):
            if rid not in seen:
                seen.add(rid)
                results.append(CombinedQueryResult(
                    node_id=rid,
                    node_type=self._infer_node_type(rid, cypher_results),
                    semantic_score=score,
                    cypher_match=rid in cypher_ids,
                    semantic_match=True,
                ))
        for rid in cypher_ids:
            if rid not in seen:
                seen.add(rid)
                results.append(CombinedQueryResult(
                    node_id=rid,
                    node_type=self._infer_node_type(rid, cypher_results),
                    semantic_score=0.0,
                    cypher_match=True,
                    semantic_match=False,
                ))
        return results

    def _merge_rank(self, cypher_ids: set[str], semantic_scores: dict[str, float],
                    cypher_results: list[dict], limit: int) -> list[CombinedQueryResult]:
        results = []
        for rid in cypher_ids:
            results.append(CombinedQueryResult(
                node_id=rid,
                node_type=self._infer_node_type(rid, cypher_results),
                semantic_score=semantic_scores.get(rid, 0.0),
                cypher_match=True,
                semantic_match=rid in semantic_scores,
            ))
        results.sort(key=lambda r: r.semantic_score, reverse=True)
        return results

    def _infer_node_type(self, node_id: str, cypher_results: list[dict]) -> str:
        for row in cypher_results:
            if str(row.get("id", "")) == node_id or str(row.get("node_id", "")) == node_id:
                return str(row.get("node_type", "File"))
            for k, v in row.items():
                if str(v) == node_id and k.endswith("_type"):
                    return str(row.get(k[:-5], "File"))
        return "File"

    def _enrich_results(self, results: list[CombinedQueryResult]) -> None:
        for r in results:
            if not r.name or not r.path:
                try:
                    row = self._graph.execute(
                        "MATCH (n:File {id: $id}) RETURN n.name AS name, n.extension AS ext",
                        {"id": r.node_id}
                    )
                    if not row:
                        row = self._graph.execute(
                            "MATCH (n:Folder {id: $id}) RETURN n.name AS name, n.is_entry_point AS is_ep",
                            {"id": r.node_id}
                        )
                    if not row:
                        row = self._graph.execute(
                            "MATCH (n:Path {path_hash: $id}) RETURN n.path_str AS name",
                            {"id": r.node_id}
                        )
                    if not row:
                        row = self._graph.execute(
                            "MATCH (n:TaxonomyNode {id: $id}) RETURN n.name AS name, n.node_type AS ntype",
                            {"id": r.node_id}
                        )
                    if not row:
                        row = self._graph.execute(
                            "MATCH (n) WHERE n.id = $id RETURN n.name AS name LIMIT 1",
                            {"id": r.node_id}
                        )

                    if row:
                        r.name = row[0].get("name") or row[0].get("path_str") or ""
                        path_row = self._graph.execute("""
                            MATCH (p:Path)<-[:FILE_HAS_PATH|FOLDER_HAS_PATH]-(n)
                            WHERE n.id = $id
                            RETURN p.path_str AS path_str LIMIT 1
                        """, {"id": r.node_id})
                        if path_row:
                            r.path = path_row[0].get("path_str") or ""
                        r.metadata = {k: v for k, v in row[0].items() if k not in ("id",)}
                except Exception:
                    pass


def intersect_query(graph, vector_index, embedder, cypher: str, semantic: str,
                    limit: int = 20, **kwargs) -> list[CombinedQueryResult]:
    cq = CombinedQuery(graph, vector_index, embedder)
    return cq.query(cypher=cypher, semantic=semantic, merge_mode="intersect", limit=limit, **kwargs)


def union_query(graph, vector_index, embedder, cypher: str, semantic: str,
                limit: int = 20, **kwargs) -> list[CombinedQueryResult]:
    cq = CombinedQuery(graph, vector_index, embedder)
    return cq.query(cypher=cypher, semantic=semantic, merge_mode="union", limit=limit, **kwargs)


def rank_query(graph, vector_index, embedder, cypher: str, semantic: str,
               limit: int = 20, **kwargs) -> list[CombinedQueryResult]:
    cq = CombinedQuery(graph, vector_index, embedder)
    return cq.query(cypher=cypher, semantic=semantic, merge_mode="rank", limit=limit, **kwargs)
