"""Path-to-taxonomy stage — converts PathArtifact objects to Path/Folder/File nodes in Kuzu."""

from __future__ import annotations

import hashlib
import logging
import os
import uuid
from dataclasses import dataclass, field
from typing import Any

from adapters.interfaces import GraphDBAdapter, VectorIndexAdapter
from adapters.pipeline import ProcessingUnit, Stage
from taxonomy.core import TaxonomyNode, NodeType, DomainType, Status, RelationType, TAXONOMY_NODE_SCHEMA

logger = logging.getLogger(__name__)


@dataclass
class PathEntry:
    path_str: str
    path_hash: str
    absolute_path: str
    relative_path: str
    depth: int
    id: str = ""


@dataclass
class FolderEntry:
    name: str
    path_hash: str
    is_entry_point: bool = False
    lifecycle_state: str = "active"
    id: str = ""


@dataclass
class FileEntry:
    name: str
    path_hash: str
    file_size: int = -1
    extension: str = ""
    modified_time: float = 0.0
    lifecycle_state: str = "active"
    id: str = ""


class PathToTaxonomyConverter:
    def __init__(self, graph: GraphDBAdapter) -> None:
        self._graph = graph
        self._entry_point_path = ""
        self._lifecycle_map: dict[str, str] = {}

    def convert_all(self, artifacts: list, entry_point_path: str = "", lifecycle_map: dict[str, str] | None = None) -> dict[str, list]:
        self._entry_point_path = entry_point_path
        self._lifecycle_map = lifecycle_map or {}
        paths: list[PathEntry] = []
        folders: list[FolderEntry] = []
        files: list[FileEntry] = []
        legacy_nodes: list[TaxonomyNode] = []

        for a in artifacts:
            p = self._to_path_entry(a)
            paths.append(p)

            if a.artifact_type == "folder_node":
                folders.append(self._to_folder_entry(a, p))
            else:
                files.append(self._to_file_entry(a, p))

            legacy_nodes.append(self._to_legacy_taxonomy_node(a))

        return {
            "paths": paths,
            "folders": folders,
            "files": files,
            "legacy_nodes": legacy_nodes,
        }

    def _to_path_entry(self, artifact) -> PathEntry:
        abs_path = artifact.path_string
        rel_path = (
            os.path.relpath(abs_path, self._entry_point_path)
            if self._entry_point_path
            else abs_path
        )
        return PathEntry(
            id=str(self._make_path_id(abs_path)),
            path_str=abs_path,
            path_hash=artifact.path_hash,
            absolute_path=abs_path,
            relative_path=rel_path,
            depth=artifact.depth,
        )

    def _to_folder_entry(self, artifact, path_entry: PathEntry) -> FolderEntry:
        name = artifact.path_string.rstrip("/\\").split("\\")[-1].split("/")[-1]
        return FolderEntry(
            id=str(self._make_type_id("folder", artifact.path_hash)),
            name=name,
            path_hash=artifact.path_hash,
            is_entry_point=(
                os.path.abspath(artifact.path_string).lower()
                == os.path.abspath(self._entry_point_path).lower()
                if self._entry_point_path
                else (artifact.depth == 0)
            ),
            lifecycle_state=self._lifecycle_map.get(artifact.path_hash, "active"),
        )

    def _to_file_entry(self, artifact, path_entry: PathEntry) -> FileEntry:
        name = artifact.path_string.rstrip("/\\").split("\\")[-1].split("/")[-1]
        return FileEntry(
            id=str(self._make_type_id("file", artifact.path_hash)),
            name=name,
            path_hash=artifact.path_hash,
            file_size=artifact.file_size,
            extension=artifact.extension,
            modified_time=artifact.modified_time,
            lifecycle_state=self._lifecycle_map.get(artifact.path_hash, "active"),
        )

    def _to_legacy_taxonomy_node(self, artifact) -> TaxonomyNode:
        name_prefix = "Folder" if artifact.artifact_type == "folder_node" else "Content"
        path_str = artifact.path_string
        return TaxonomyNode(
            id=self._make_path_id(path_str),
            name=f"{name_prefix}:{path_str}",
            node_type=NodeType.PATH,
            domain=DomainType.ENTITY,
            status=Status.DOCUMENTED,
            source_file=path_str,
            properties=[str(artifact.depth), artifact.extension],
            metadata={
                "artifact_type": artifact.artifact_type,
                "path_string": path_str,
                "path_hash": artifact.path_hash,
                "depth": artifact.depth,
                "extension": artifact.extension,
                "file_size": artifact.file_size,
                "modified_time": artifact.modified_time,
                "parent_path": artifact.parent_path,
                "is_dir": artifact.is_dir,
            },
        )

    def write_to_kuzu(self, entries: dict[str, list], artifacts: list | None = None) -> dict[str, int]:
        self._ensure_tables()

        created = 0
        updated = 0
        errors: list[str] = []

        paths = entries["paths"]
        folders = entries["folders"]
        files = entries["files"]
        legacy_nodes = entries["legacy_nodes"]

        # ── Path nodes ──
        for entry in paths:
            try:
                existing = self._graph.execute(
                    "MATCH (p:Path {id: $id}) RETURN count(*) AS cnt",
                    {"id": entry.id},
                )
                if existing[0]["cnt"] > 0:
                    self._graph.update_node("Path", entry.id, {
                        "path_str": entry.path_str,
                        "path_hash": entry.path_hash,
                        "absolute_path": entry.absolute_path,
                        "relative_path": entry.relative_path,
                        "depth": entry.depth,
                    })
                    updated += 1
                    continue

                self._graph.execute(
                    "CREATE (p:Path {"
                    "id: $id, "
                    "path_str: $ps, "
                    "path_hash: $ph, "
                    "absolute_path: $ap, "
                    "relative_path: $rp, "
                    "depth: $d"
                    "})",
                    {
                        "id": entry.id,
                        "ps": entry.path_str,
                        "ph": entry.path_hash,
                        "ap": entry.absolute_path,
                        "rp": entry.relative_path,
                        "d": entry.depth,
                    },
                )
                created += 1
            except RuntimeError as e:
                errors.append(f"Path node {entry.id}: {e}")
                logger.warning("Kuzu write error (Path node %s): %s", entry.id, e)

        # ── Folder nodes + HAS_PATH edges ──
        for entry in folders:
            try:
                existing = self._graph.execute(
                    "MATCH (f:Folder {id: $id}) RETURN count(*) AS cnt",
                    {"id": entry.id},
                )
                if existing[0]["cnt"] > 0:
                    self._graph.update_node("Folder", entry.id, {
                        "name": entry.name,
                        "is_entry_point": entry.is_entry_point,
                        "lifecycle_state": entry.lifecycle_state,
                    })
                    updated += 1
                else:
                    self._graph.execute(
                        "CREATE (f:Folder {"
                        "id: $id, "
                        "name: $n, "
                        "path_hash: $ph, "
                        "is_entry_point: $iep, "
                        "lifecycle_state: $ls"
                        "})",
                        {
                            "id": entry.id,
                            "n": entry.name,
                            "ph": entry.path_hash,
                            "iep": entry.is_entry_point,
                            "ls": entry.lifecycle_state,
                        },
                    )
                    created += 1

                self._ensure_has_path_edge("Folder", entry.id, entry.path_hash)
            except RuntimeError as e:
                errors.append(f"Folder node {entry.id}: {e}")
                logger.warning("Kuzu write error (Folder node %s): %s", entry.id, e)

        # ── File nodes + HAS_PATH edges ──
        for entry in files:
            try:
                existing = self._graph.execute(
                    "MATCH (f:File {id: $id}) RETURN count(*) AS cnt",
                    {"id": entry.id},
                )
                if existing[0]["cnt"] > 0:
                    self._graph.update_node("File", entry.id, {
                        "name": entry.name,
                        "file_size": entry.file_size,
                        "extension": entry.extension,
                        "modified_time": entry.modified_time,
                        "lifecycle_state": entry.lifecycle_state,
                    })
                    updated += 1
                else:
                    self._graph.execute(
                        "CREATE (f:File {"
                        "id: $id, "
                        "name: $n, "
                        "path_hash: $ph, "
                        "file_size: $fs, "
                        "extension: $e, "
                        "modified_time: $mt, "
                        "lifecycle_state: $ls"
                        "})",
                        {
                            "id": entry.id,
                            "n": entry.name,
                            "ph": entry.path_hash,
                            "fs": entry.file_size,
                            "e": entry.extension,
                            "mt": entry.modified_time,
                            "ls": entry.lifecycle_state,
                        },
                    )
                    created += 1

                self._ensure_has_path_edge("File", entry.id, entry.path_hash)
            except RuntimeError as e:
                errors.append(f"File node {entry.id}: {e}")
                logger.warning("Kuzu write error (File node %s): %s", entry.id, e)

        # ── Dual-write: legacy TaxonomyNode table ──
        self._write_legacy_nodes(legacy_nodes)

        # ── Parent-child hierarchy edges ──
        ph_to_path = {p.path_hash: p.path_str for p in paths}
        ph_to_node: dict[str, tuple[str, str]] = {}
        for entry in folders:
            ph_to_node[entry.path_hash] = ("Folder", entry.id)
        for entry in files:
            ph_to_node[entry.path_hash] = ("File", entry.id)

        for entry in folders:
            path_str = ph_to_path.get(entry.path_hash, "")
            if not path_str:
                continue
            parent_path = os.path.dirname(path_str)
            if not parent_path or parent_path == path_str:
                continue
            parent_hash = hashlib.sha256(parent_path.replace("\\", "/").lower().encode()).hexdigest()
            parent_info = ph_to_node.get(parent_hash)
            if parent_info and parent_info[0] == "Folder":
                try:
                    existing = self._graph.execute(
                        "MATCH (a:Folder {id: $aid})-[r:FOLDER_CONTAINS_FOLDER]->(b:Folder {id: $bid}) RETURN count(*) AS cnt",
                        {"aid": parent_info[1], "bid": entry.id},
                    )
                    if existing[0]["cnt"] == 0:
                        self._graph.execute(
                            "MATCH (a:Folder {id: $aid}), (b:Folder {id: $bid}) CREATE (a)-[:FOLDER_CONTAINS_FOLDER]->(b)",
                            {"aid": parent_info[1], "bid": entry.id},
                        )
                except RuntimeError:
                    pass

        for entry in files:
            path_str = ph_to_path.get(entry.path_hash, "")
            if not path_str:
                continue
            parent_path = os.path.dirname(path_str)
            if not parent_path:
                continue
            parent_hash = hashlib.sha256(parent_path.replace("\\", "/").lower().encode()).hexdigest()
            parent_info = ph_to_node.get(parent_hash)
            # If parent Folder not in current batch, look it up in the DB
            if not parent_info or parent_info[0] != "Folder":
                parent_row = self._graph.execute(
                    "MATCH (f:Folder {path_hash: $ph}) RETURN f.id AS fid",
                    {"ph": parent_hash},
                )
                if parent_row:
                    parent_info = ("Folder", parent_row[0]["fid"])
            if parent_info and parent_info[0] == "Folder":
                try:
                    existing = self._graph.execute(
                        "MATCH (a:Folder {id: $aid})-[r:FOLDER_CONTAINS_FILE]->(b:File {id: $bid}) RETURN count(*) AS cnt",
                        {"aid": parent_info[1], "bid": entry.id},
                    )
                    if existing[0]["cnt"] == 0:
                        self._graph.execute(
                            "MATCH (a:Folder {id: $aid}), (b:File {id: $bid}) CREATE (a)-[:FOLDER_CONTAINS_FILE]->(b)",
                            {"aid": parent_info[1], "bid": entry.id},
                        )
                except RuntimeError:
                    pass

        # ── Sibling edges ──
        self._create_sibling_edges()

        # ── Layer nodes + LAYER_HAS_PATH edges ──
        self._populate_layers(artifacts or [])

        result = {"created": created, "updated": updated}
        if errors:
            result["errors"] = errors
        return result

    def _ensure_has_path_edge(self, source_table: str, source_id: str, path_hash: str) -> None:
        path_rows = self._graph.execute(
            "MATCH (p:Path {path_hash: $ph}) RETURN p.id AS pid",
            {"ph": path_hash},
        )
        if not path_rows:
            return
        path_id = path_rows[0]["pid"]

        rel_table = f"{source_table}_HAS_PATH"
        existing = self._graph.execute(
            f"MATCH (a:{source_table} {{id: $sid}})-[r:{rel_table}]->(b:Path {{id: $pid}}) "
            "RETURN count(*) AS cnt",
            {"sid": source_id, "pid": path_id},
        )
        if existing[0]["cnt"] > 0:
            return

        self._graph.execute(
            f"MATCH (a:{source_table} {{id: $sid}}), (b:Path {{id: $pid}}) "
            f"CREATE (a)-[:{rel_table}]->(b)",
            {"sid": source_id, "pid": path_id},
        )

    def _write_legacy_nodes(self, nodes: list[TaxonomyNode]) -> None:
        for node in nodes:
            node_id = str(node.id)
            meta = node.metadata
            path_string = meta.get("path_string", node.source_file)
            path_hash = meta.get("path_hash", "")
            depth = meta.get("depth", 0)
            extension = meta.get("extension", "")
            is_dir = meta.get("is_dir", False)
            file_size = meta.get("file_size", -1)
            modified_time = meta.get("modified_time", 0.0)
            parent_path = meta.get("parent_path", "")
            artifact_type = meta.get("artifact_type", "")

            existing = self._graph.execute(
                "MATCH (n:TaxonomyNode {id: $id}) RETURN count(*) AS cnt",
                {"id": node_id},
            )
            if existing[0]["cnt"] > 0:
                continue

            # Safe-write: only set properties that exist in the shared schema
            all_props = {
                "id": node_id,
                "uuid": node_id,
                "name": node.name,
                "source_file": path_string,
                "node_type": "path",
                "depth": depth,
                "extension": extension,
                "path_hash": path_hash,
                "file_size": file_size,
                "is_dir": is_dir,
                "artifact_type": artifact_type,
                "parent_path": parent_path,
                "modified_time": modified_time,
                "lifecycle_state": "active",
            }
            safe_props = {k: v for k, v in all_props.items() if k in TAXONOMY_NODE_SCHEMA}
            cols = ", ".join(f"{k}: ${k}" for k in safe_props)
            try:
                self._graph.execute(
                    f"CREATE (n:TaxonomyNode {{{cols}}})",
                    safe_props,
                )
            except RuntimeError:
                pass

    def _create_sibling_edges(self) -> None:
        # ── Folder sibling edges ──
        parent_rows = self._graph.execute(
            "MATCH (p:Folder)-[:FOLDER_CONTAINS_FOLDER]->(c:Folder) "
            "RETURN DISTINCT p.id AS pid"
        )
        for row in parent_rows:
            pid = row["pid"]
            children = self._graph.execute(
                "MATCH (p:Folder {id: $pid})-[:FOLDER_CONTAINS_FOLDER]->(c:Folder) "
                "RETURN c.id AS cid",
                {"pid": pid},
            )
            cids = [c["cid"] for c in children]
            for i in range(len(cids)):
                for j in range(i + 1, len(cids)):
                    try:
                        self._graph.execute(
                            "MATCH (a:Folder {id: $aid}), (b:Folder {id: $bid}) "
                            "CREATE (a)-[:FOLDER_SIBLING_OF]->(b)",
                            {"aid": cids[i], "bid": cids[j]},
                        )
                    except RuntimeError:
                        pass
                    try:
                        self._graph.execute(
                            "MATCH (a:Folder {id: $aid}), (b:Folder {id: $bid}) "
                            "CREATE (a)-[:FOLDER_SIBLING_OF]->(b)",
                            {"aid": cids[j], "bid": cids[i]},
                        )
                    except RuntimeError:
                        pass

        # ── File sibling edges ──
        parent_rows = self._graph.execute(
            "MATCH (p:Folder)-[:FOLDER_CONTAINS_FILE]->(c:File) "
            "RETURN DISTINCT p.id AS pid"
        )
        for row in parent_rows:
            pid = row["pid"]
            children = self._graph.execute(
                "MATCH (p:Folder {id: $pid})-[:FOLDER_CONTAINS_FILE]->(c:File) "
                "RETURN c.id AS cid",
                {"pid": pid},
            )
            cids = [c["cid"] for c in children]
            for i in range(len(cids)):
                for j in range(i + 1, len(cids)):
                    try:
                        self._graph.execute(
                            "MATCH (a:File {id: $aid}), (b:File {id: $bid}) "
                            "CREATE (a)-[:FILE_SIBLING_OF]->(b)",
                            {"aid": cids[i], "bid": cids[j]},
                        )
                    except RuntimeError:
                        pass
                    try:
                        self._graph.execute(
                            "MATCH (a:File {id: $aid}), (b:File {id: $bid}) "
                            "CREATE (a)-[:FILE_SIBLING_OF]->(b)",
                            {"aid": cids[j], "bid": cids[i]},
                        )
                    except RuntimeError:
                        pass

    def _populate_layers(self, artifacts: list) -> None:
        if not artifacts:
            return

        depth_stats: dict[int, dict] = {}
        for a in artifacts:
            d = a.depth
            if d not in depth_stats:
                depth_stats[d] = {"file_count": 0, "folder_count": 0, "total_size": 0}
            if a.is_dir:
                depth_stats[d]["folder_count"] += 1
            else:
                depth_stats[d]["file_count"] += 1
                if a.file_size > 0:
                    depth_stats[d]["total_size"] += a.file_size

        path_rows = self._graph.execute(
            "MATCH (p:Path) RETURN p.depth AS depth, p.path_hash AS ph, p.path_str AS ps"
        )

        paths_by_depth: dict[int, list[dict]] = {}
        for row in path_rows:
            d = row["depth"]
            if d not in paths_by_depth:
                paths_by_depth[d] = []
            paths_by_depth[d].append({"path_hash": row["ph"], "path_str": row["ps"]})

        for depth, path_list in paths_by_depth.items():
            stats = depth_stats.get(depth, {"file_count": 0, "folder_count": 0, "total_size": 0})
            layer_id = hashlib.sha256(f"layer:{depth}".encode()).hexdigest()
            layer_name = f"Layer {depth}"
            layer_label = f"level-{depth}"

            try:
                existing = self._graph.execute(
                    "MATCH (l:Layer {id: $id}) RETURN count(*) AS cnt",
                    {"id": layer_id},
                )
                if existing[0]["cnt"] > 0:
                    self._graph.update_node("Layer", layer_id, {
                        "name": layer_name,
                        "level": depth,
                        "label": layer_label,
                        "file_count": stats["file_count"],
                        "folder_count": stats["folder_count"],
                        "total_size": stats["total_size"],
                        "lifecycle_state": "active",
                    })
                else:
                    self._graph.execute(
                        "CREATE (l:Layer {"
                        "id: $id, "
                        "name: $n, "
                        "path_hash: $ph, "
                        "level: $lvl, "
                        "label: $lbl, "
                        "file_count: $fc, "
                        "folder_count: $foc, "
                        "total_size: $ts, "
                        "lifecycle_state: $ls"
                        "})",
                        {
                            "id": layer_id,
                            "n": layer_name,
                            "ph": layer_id,
                            "lvl": depth,
                            "lbl": layer_label,
                            "fc": stats["file_count"],
                            "foc": stats["folder_count"],
                            "ts": stats["total_size"],
                            "ls": "active",
                        },
                    )

                for p in path_list:
                    try:
                        existing_edge = self._graph.execute(
                            "MATCH (l:Layer {id: $lid})-[r:LAYER_HAS_PATH]->(p:Path {path_hash: $ph}) RETURN count(*) AS cnt",
                            {"lid": layer_id, "ph": p["path_hash"]},
                        )
                        if existing_edge[0]["cnt"] == 0:
                            self._graph.execute(
                                "MATCH (l:Layer {id: $lid}), (p:Path {path_hash: $ph}) CREATE (l)-[:LAYER_HAS_PATH]->(p)",
                                {"lid": layer_id, "ph": p["path_hash"]},
                            )
                    except RuntimeError:
                        pass

            except RuntimeError as e:
                logger.warning("Layer node write error (depth %s): %s", depth, e)

    def _ensure_tables(self) -> None:
        dimension = 384
        tables = {
            "Path": {
                "id": "STRING",
                "path_str": "STRING",
                "path_hash": "STRING",
                "absolute_path": "STRING",
                "relative_path": "STRING",
                "depth": "INT64",
            },
            "Folder": {
                "id": "STRING",
                "name": "STRING",
                "path_hash": "STRING",
                "is_entry_point": "BOOL",
                "lifecycle_state": "STRING",
                "is_gitignored": "BOOL DEFAULT false",
                "embedding": f"FLOAT[{dimension}]",
            },
            "File": {
                "id": "STRING",
                "name": "STRING",
                "path_hash": "STRING",
                "file_size": "INT64",
                "extension": "STRING",
                "modified_time": "DOUBLE",
                "lifecycle_state": "STRING",
                "is_gitignored": "BOOL DEFAULT false",
                "embedding": f"FLOAT[{dimension}]",
            },
            "Layer": {
                "id": "STRING",
                "name": "STRING",
                "path_hash": "STRING",
                "level": "INT64",
                "label": "STRING",
                "file_count": "INT64",
                "folder_count": "INT64",
                "total_size": "INT64",
                "lifecycle_state": "STRING",
                "embedding": f"FLOAT[{dimension}]",
            },
        }
        for tbl_name, schema in tables.items():
            try:
                self._graph.create_node_table(tbl_name, schema, "id")
            except RuntimeError:
                pass
            # Ensure new columns exist (backward compat for existing tables)
            if tbl_name == "Layer":
                for col in ("file_count", "folder_count", "total_size"):
                    try:
                        self._graph.execute(f"ALTER TABLE Layer ADD COLUMN {col} INT64")
                    except RuntimeError:
                        pass
            if tbl_name in ("File", "Folder"):
                try:
                    self._graph.execute(f"ALTER TABLE {tbl_name} ADD COLUMN is_gitignored BOOL DEFAULT false")
                except RuntimeError:
                    pass

        rel_tables = [
            ("FOLDER_HAS_PATH", "Folder", "Path"),
            ("FILE_HAS_PATH", "File", "Path"),
            ("LAYER_HAS_PATH", "Layer", "Path"),
            ("FOLDER_CONTAINS_FOLDER", "Folder", "Folder"),
            ("FOLDER_CONTAINS_FILE", "Folder", "File"),
            ("FOLDER_SIBLING_OF", "Folder", "Folder"),
            ("FILE_SIBLING_OF", "File", "File"),
        ]
        for rel_name, from_tbl, to_tbl in rel_tables:
            try:
                self._graph.create_rel_table(rel_name, from_tbl, to_tbl, {})
            except RuntimeError:
                pass

        # ── Generic semantic relation tables (extensible via relation_type discriminator) ──
        generic_rel_props = {
            "relation_type": "STRING DEFAULT ''",
            "direction": "STRING DEFAULT 'outbound'",
            "confidence": "DOUBLE DEFAULT 0.0",
            "description": "STRING DEFAULT ''",
            "tags": "STRING DEFAULT ''",
            "metadata_json": "STRING DEFAULT '{}'",
            "source": "STRING DEFAULT 'auto'",
            "context_id": "STRING DEFAULT ''",
        }
        for rel_name, from_tbl, to_tbl in [
            ("SEMANTIC_RELATION", "File", "File"),
            ("SEMANTIC_CONTAINMENT", "Folder", "File"),
        ]:
            try:
                self._graph.create_rel_table(rel_name, from_tbl, to_tbl, generic_rel_props)
            except RuntimeError:
                try:
                    self._graph.execute(f"DROP TABLE {rel_name}")
                    self._graph.create_rel_table(rel_name, from_tbl, to_tbl, generic_rel_props)
                except RuntimeError:
                    pass

        # Legacy TaxonomyNode table (shared schema with taxonomy pipeline)
        try:
            self._graph.create_node_table("TaxonomyNode", TAXONOMY_NODE_SCHEMA, "id")
        except RuntimeError:
            pass

        # ── Context System tables (08_context_system.md) ──
        try:
            self._graph.create_node_table("Context", {
                "id": "STRING",
                "name": "STRING",
                "description": "STRING DEFAULT ''",
                "scope": "STRING DEFAULT 'custom'",
                "tags": "STRING DEFAULT ''",
                "metadata_json": "STRING DEFAULT '{}'",
                "created_at": "DOUBLE DEFAULT 0.0",
                "lifecycle_state": "STRING DEFAULT 'active'",
                "relation_ids": "STRING DEFAULT '[]'",
            }, "id")
        except RuntimeError:
            pass

        for participant_type in ["File", "Folder", "Layer", "Path", "TaxonomyNode"]:
            try:
                self._graph.create_rel_table(
                    f"CONTEXT_HAS_{participant_type.upper()}",
                    "Context", participant_type,
                    {
                        "role": "STRING DEFAULT ''",
                        "added_at": "DOUBLE DEFAULT 0.0",
                        "metadata_json": "STRING DEFAULT '{}'",
                    },
                )
            except RuntimeError:
                pass

    @staticmethod
    def _make_path_id(path_string: str) -> uuid.UUID:
        return uuid.uuid5(uuid.NAMESPACE_DNS, f"path:{path_string}")

    @staticmethod
    def _make_type_id(type_prefix: str, path_hash: str) -> uuid.UUID:
        return uuid.uuid5(uuid.NAMESPACE_DNS, f"{type_prefix}:{path_hash}")


class _PathToTaxonomyUnit(ProcessingUnit):
    def __init__(
        self,
        converter: PathToTaxonomyConverter,
        vector_index: VectorIndexAdapter | None = None,
        cache_manager: Any | None = None,
    ) -> None:
        self._converter = converter
        self._vector_index = vector_index
        self._cache_manager = cache_manager
        self._content_tables_cache: list[str] | None = None

    def _discover_content_tables(self) -> list[str]:
        if self._content_tables_cache is not None:
            return self._content_tables_cache
        known_system = {"Path", "Folder", "File", "Layer", "TaxonomyNode",
                        "NodeType", "DomainType", "RelationType", "Status"}
        result: list[str] = []
        try:
            rows = self._converter._graph.execute("CALL show_tables() RETURN *")
            for row in rows:
                name = row.get("name")
                if name is None:
                    vals = list(row.values())
                    if len(vals) >= 2:
                        name = vals[1]
                if not name or name in known_system:
                    continue
                try:
                    self._converter._graph.execute(
                        f"MATCH (n:{name}) WHERE n.source_path IS NOT NULL RETURN count(*) AS cnt LIMIT 1"
                    )
                    result.append(name)
                except RuntimeError:
                    pass
        except RuntimeError:
            pass
        self._content_tables_cache = result
        return result

    def process(self, payload: dict, /) -> dict:
        artifacts = payload.get("path_artifacts", [])
        entry_point = payload.get("entry_point_path", "")

        lifecycle_map: dict[str, str] = {}
        cc = payload.get("cache_classification", {})
        for category, state in [("new", "created"), ("changed", "modified"), ("active", "active")]:
            for item in cc.get(category, []):
                if isinstance(item, dict):
                    ph = item.get("path_hash", "")
                    if ph:
                        lifecycle_map[ph] = state
                elif hasattr(item, "path_hash"):
                    lifecycle_map[item.path_hash] = state

        entries = self._converter.convert_all(artifacts, entry_point_path=entry_point, lifecycle_map=lifecycle_map)
        try:
            metrics = self._converter.write_to_kuzu(entries, artifacts)
        except RuntimeError as e:
            logger.error("Kuzu write failed in path_to_taxonomy: %s", e)
            metrics = {"created": 0, "updated": 0, "errors": [str(e)]}
            payload["path_taxonomy_errors"] = metrics.get("errors", [])

        # Handle deletions: mark Folder/File/TaxonomyNode as deleted in Kuzu
        deleted_count = 0
        content_ids_to_remove: list[int] = []
        content_tables = self._discover_content_tables()

        for item in cc.get("deleted", []):
            ph = item.get("path_hash", "") if isinstance(item, dict) else getattr(item, "path_hash", "")
            path = item.get("path", "") if isinstance(item, dict) else getattr(item, "path", "")
            if not ph:
                continue
            for table in ("Folder", "File", "TaxonomyNode"):
                try:
                    self._converter._graph.execute(
                        f"MATCH (n:{table} {{path_hash: $ph}}) SET n.lifecycle_state = 'deleted'",
                        {"ph": ph},
                    )
                except RuntimeError:
                    pass

            # Content cascade — find and mark content nodes linked to this file
            if path:
                norm_path = path.replace("\\", "/").rstrip("/").lower()
                if not norm_path:
                    norm_path = "/"
                for tbl in content_tables:
                    try:
                        rows = self._converter._graph.execute(
                            f"MATCH (n:{tbl} {{source_path: $sp}}) RETURN n.id AS cid",
                            {"sp": norm_path},
                        )
                        for row in rows:
                            cid = row["cid"]
                            try:
                                self._converter._graph.update_node(tbl, cid, {"lifecycle_state": "deleted"})
                            except RuntimeError:
                                pass
                            content_ids_to_remove.append(cid)
                    except RuntimeError:
                        pass

            deleted_count += 1

        # Remove from vector index
        if content_ids_to_remove and self._vector_index is not None:
            try:
                self._vector_index.remove(content_ids_to_remove)
            except (RuntimeError, ValueError) as e:
                logger.warning("Vector index removal failed during content cascade: %s", e)

        # Update cache
        if content_ids_to_remove and self._cache_manager is not None:
            try:
                for cid in content_ids_to_remove:
                    self._cache_manager.invalidate("nodes", str(cid))
            except Exception as e:
                logger.warning("Cache invalidation failed during content cascade: %s", e)

        payload["path_taxonomy_metrics"] = metrics
        payload["path_deleted_count"] = deleted_count
        payload["path_content_ids_removed"] = len(content_ids_to_remove)
        payload["path_nodes_count"] = (
            len(entries["paths"])
            + len(entries["folders"])
            + len(entries["files"])
        )
        return payload


class PathToTaxonomyStage(Stage):
    def __init__(
        self,
        converter: PathToTaxonomyConverter,
        vector_index: VectorIndexAdapter | None = None,
        cache_manager: Any | None = None,
    ) -> None:
        super().__init__("path_to_taxonomy", [_PathToTaxonomyUnit(converter, vector_index, cache_manager)])

    def execute(self, payload: dict, /) -> dict:
        for unit in self.units:
            payload = unit.process(payload)
        return payload
