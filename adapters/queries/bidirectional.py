"""Bi-directional taxonomy<->content query interface using (:Path) node as bridge."""

from __future__ import annotations

import hashlib
from typing import Any

from adapters.interfaces import GraphDBAdapter


def _normalize_path(path: str) -> str:
    normalized = path.replace("\\", "/").rstrip("/")
    return normalized.lower() if normalized else "/"


def _compute_path_hash(path: str) -> str:
    normalized = path.replace("\\", "/").lower()
    return hashlib.sha256(normalized.encode()).hexdigest()


_KNOWN_SYSTEM = {
    "Path", "Folder", "File", "Layer", "TaxonomyNode",
    "NodeType", "DomainType", "RelationType", "Status",
}


class BiDirectionalQuery:
    """Query bridge between TaxonomyNode, Path, and dynamic content tables."""

    def __init__(self, graph: GraphDBAdapter) -> None:
        self._graph = graph
        self._content_tables: list[str] | None = None

    def content_for_taxonomy(self, taxonomy_node_id: str) -> list[dict[str, Any]]:
        """Return all content nodes linked to a taxonomy node via its source_file."""
        taxon = self._graph.execute(
            "MATCH (t:TaxonomyNode {id: $id}) "
            "RETURN t.source_file AS source_file, t.name AS name, "
            "t.path_hash AS path_hash, t.id AS id",
            {"id": taxonomy_node_id},
        )
        if not taxon:
            return []

        source_file = (taxon[0].get("source_file", "") or "")
        name = taxon[0].get("name", "") or ""
        path_hash = taxon[0].get("path_hash", "") or ""

        candidates: set[str] = set()
        if source_file:
            candidates.add(source_file)
            candidates.add(_normalize_path(source_file))

        if not candidates and path_hash:
            paths = self._graph.execute(
                "MATCH (p:Path {path_hash: $ph}) RETURN p.path_str AS ps, p.absolute_path AS ap",
                {"ph": path_hash},
            )
            for r in paths:
                for v in (r.get("ps"), r.get("ap")):
                    if v:
                        candidates.add(v)
                        candidates.add(_normalize_path(v))

        candidates.discard("")
        return self._query_content_from(candidates, taxon_name=name, path_hash=path_hash)

    def taxonomy_for_content(self, content_id: int, content_table: str) -> list[dict[str, Any]]:
        """Return TaxonomyNode(s) linked to a content node via source_path/path_hash."""
        content = self._graph.execute(
            f"MATCH (c:{content_table} {{id: $id}}) "
            "RETURN c.source_path AS source_path",
            {"id": content_id},
        )
        if not content:
            return []
        source_path = (content[0].get("source_path", "") or "")
        if not source_path:
            return []

        computed_hash = _compute_path_hash(source_path)

        candidates: set[str] = {source_path}

        path_rows = self._graph.execute(
            "MATCH (p:Path {path_hash: $ph}) RETURN p.path_str AS ps, p.absolute_path AS ap",
            {"ph": computed_hash},
        )
        for r in path_rows:
            for v in (r.get("ps"), r.get("ap")):
                if v:
                    candidates.add(v)

        seen: set[str] = set()
        results: list[dict[str, Any]] = []

        for c in candidates:
            rows = self._graph.execute(
                "MATCH (t:TaxonomyNode) WHERE t.source_file = $sp "
                "RETURN t.name AS name, t.node_type AS node_type, "
                "t.source_file AS source_file, t.id AS id",
                {"sp": c},
            )
            for r in rows:
                tid = r.get("id", "") or ""
                if tid and tid not in seen:
                    seen.add(tid)
                    results.append({
                        "name": r.get("name", "") or "",
                        "node_type": r.get("node_type", "") or "",
                        "source_file": r.get("source_file", "") or "",
                        "id": tid,
                    })

        if not results:
            rows = self._graph.execute(
                "MATCH (t:TaxonomyNode {path_hash: $ph}) "
                "RETURN t.name AS name, t.node_type AS node_type, "
                "t.source_file AS source_file, t.id AS id",
                {"ph": computed_hash},
            )
            for r in rows:
                tid = r.get("id", "") or ""
                if tid and tid not in seen:
                    seen.add(tid)
                    results.append({
                        "name": r.get("name", "") or "",
                        "node_type": r.get("node_type", "") or "",
                        "source_file": r.get("source_file", "") or "",
                        "id": tid,
                    })

        return results

    def full_path_context(self, path_str: str) -> dict[str, Any]:
        """Return Path, File/Folder, content, and taxonomy for a given path."""
        norm = _normalize_path(path_str)
        ph = _compute_path_hash(path_str)

        path_info = self._match_path_node(path_str, norm, ph)
        file_folder = self._match_file_folder(path_str)
        content = self._query_content_from({norm})
        taxonomy = self._match_taxonomy(path_str, norm, ph)

        return {
            "path": path_info,
            "file_folder": file_folder,
            "content": content,
            "taxonomy": taxonomy,
        }

    def discover_content_tables(self) -> list[str]:
        """Auto-discover content node tables via CALL show_tables()."""
        if self._content_tables is not None:
            return self._content_tables

        result: list[str] = []
        try:
            rows = self._graph.execute("CALL show_tables() RETURN *")
            for row in rows:
                name = row.get("name") or row.get("table_name")
                if name is None:
                    vals = list(row.values())
                    if len(vals) >= 2:
                        name = vals[1]
                if not name or name in _KNOWN_SYSTEM:
                    continue
                try:
                    self._graph.execute(
                        f"MATCH (n:{name}) WHERE n.source_path IS NOT NULL "
                        "RETURN count(*) AS cnt LIMIT 1"
                    )
                    result.append(name)
                except RuntimeError:
                    pass
        except RuntimeError:
            pass
        self._content_tables = result
        return result

    # ── internal helpers ──────────────────────────────────────

    def _query_content_from(
        self, candidates: set[str], taxon_name: str = "", path_hash: str = "",
    ) -> list[dict[str, Any]]:
        """Iterate content tables, collect nodes whose source_path matches."""
        results: list[dict[str, Any]] = []
        seen: set[tuple[str, int]] = set()

        for table in self.discover_content_tables():
            for c in candidates:
                try:
                    rows = self._graph.execute(
                        f"MATCH (c:{table}) WHERE c.source_path = $sp "
                        "RETURN c.id AS cid, c.text AS text, c.source_path AS sp",
                        {"sp": c},
                    )
                    for r in rows:
                        cid = r.get("cid")
                        if cid is None:
                            continue
                        key = (table, int(cid))
                        if key in seen:
                            continue
                        seen.add(key)
                        results.append({
                            "taxonomy_name": taxon_name,
                            "path": c,
                            "content_id": cid,
                            "content_text": r.get("text"),
                            "content_table": table,
                            "source_path": r.get("sp", "") or "",
                            "artifact_type": table,
                        })
                except RuntimeError:
                    continue

        if not results and path_hash:
            for table in self.discover_content_tables():
                try:
                    path_rows = self._graph.execute(
                        "MATCH (p:Path {path_hash: $ph}) "
                        "OPTIONAL MATCH (f:File)-[:FILE_HAS_PATH]->(p) "
                        "RETURN p.path_str AS ps",
                        {"ph": path_hash},
                    )
                    for pr in path_rows:
                        ps = pr.get("ps") or ""
                        if ps:
                            inner = self._graph.execute(
                                f"MATCH (c:{table}) WHERE c.source_path = $sp "
                                "RETURN c.id AS cid, c.text AS text, c.source_path AS sp",
                                {"sp": _normalize_path(ps)},
                            )
                            for r in inner:
                                cid = r.get("cid")
                                if cid is None:
                                    continue
                                key = (table, int(cid))
                                if key in seen:
                                    continue
                                seen.add(key)
                                results.append({
                                    "taxonomy_name": taxon_name,
                                    "path": ps,
                                    "content_id": cid,
                                    "content_text": r.get("text"),
                                    "content_table": table,
                                    "source_path": r.get("sp", "") or "",
                                    "artifact_type": table,
                                })
                except RuntimeError:
                    continue

        return results

    def _match_path_node(self, raw: str, norm: str, ph: str) -> list[dict[str, Any]]:
        """Find a Path node matching the given path string."""
        for ps in (raw, norm):
            rows = self._graph.execute(
                "MATCH (p:Path) WHERE p.path_str = $ps OR p.absolute_path = $ps "
                "OR p.relative_path = $ps "
                "RETURN p.id AS id, p.path_str AS path_str, p.path_hash AS path_hash, "
                "p.absolute_path AS absolute_path, p.relative_path AS relative_path, "
                "p.depth AS depth",
                {"ps": ps},
            )
            if rows:
                return [dict(r) for r in rows]

        if ph:
            rows = self._graph.execute(
                "MATCH (p:Path {path_hash: $ph}) "
                "RETURN p.id AS id, p.path_str AS path_str, p.path_hash AS path_hash, "
                "p.absolute_path AS absolute_path, p.relative_path AS relative_path, "
                "p.depth AS depth",
                {"ph": ph},
            )
            if rows:
                return [dict(r) for r in rows]
        return []

    def _match_file_folder(self, path_str: str) -> list[dict[str, Any]]:
        """Find File/Folder nodes linked to Path via HAS_PATH."""
        rows = self._graph.execute(
            "MATCH (p:Path) WHERE p.path_str = $ps OR p.absolute_path = $ps "
            "OPTIONAL MATCH (f:File)-[:FILE_HAS_PATH]->(p) "
            "OPTIONAL MATCH (fo:Folder)-[:FOLDER_HAS_PATH]->(p) "
            "RETURN DISTINCT f.id AS file_id, f.name AS file_name, "
            "f.file_size AS file_size, f.extension AS extension, "
            "f.lifecycle_state AS file_ls, "
            "fo.id AS folder_id, fo.name AS folder_name, "
            "fo.is_entry_point AS is_entry_point, fo.lifecycle_state AS folder_ls",
            {"ps": path_str},
        )
        return [dict(r) for r in rows] if rows else []

    def _match_taxonomy(self, raw: str, norm: str, ph: str) -> list[dict[str, Any]]:
        """Find TaxonomyNode matching path string or path_hash."""
        seen: set[str] = set()
        results: list[dict[str, Any]] = []

        for candidate in {raw, norm}:
            rows = self._graph.execute(
                "MATCH (t:TaxonomyNode) WHERE t.source_file = $sp "
                "RETURN t.name AS name, t.node_type AS node_type, "
                "t.source_file AS source_file, t.id AS id",
                {"sp": candidate},
            )
            for r in rows:
                tid = r.get("id", "") or ""
                if tid and tid not in seen:
                    seen.add(tid)
                    results.append({
                        "name": r.get("name", "") or "",
                        "node_type": r.get("node_type", "") or "",
                        "source_file": r.get("source_file", "") or "",
                        "id": tid,
                    })

        if ph:
            rows = self._graph.execute(
                "MATCH (t:TaxonomyNode {path_hash: $ph}) "
                "RETURN t.name AS name, t.node_type AS node_type, "
                "t.source_file AS source_file, t.id AS id",
                {"ph": ph},
            )
            for r in rows:
                tid = r.get("id", "") or ""
                if tid and tid not in seen:
                    seen.add(tid)
                    results.append({
                        "name": r.get("name", "") or "",
                        "node_type": r.get("node_type", "") or "",
                        "source_file": r.get("source_file", "") or "",
                        "id": tid,
                    })

        return results
