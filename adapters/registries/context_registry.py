"""Context System — named groupings of related nodes with participants, semantic relations, tags, and metadata.

Matches spec from docs/System_Entities/08_context_system.md.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from enum import Enum

logger = logging.getLogger(__name__)


class ScopeType(str, Enum):
    FILE = "file"
    FOLDER = "folder"
    LAYER = "layer"
    CROSS_LAYER = "cross_layer"
    DOMAIN = "domain"
    CUSTOM = "custom"


class Context:
    """A named grouping of related nodes. Matches spec from 08_context_system.md."""

    def __init__(self, id: str, name: str, description: str = "",
                 scope: str = "custom", tags: list[str] | None = None,
                 metadata: dict | None = None,
                 relation_ids: list[str] | None = None):
        self.id = id
        self.name = name
        self.description = description
        self.scope = scope
        self.tags = tags or []
        self.metadata = metadata or {}
        self.relation_ids = relation_ids or []
        self._graph = None

    # ── Participant Management ──

    def add_participant(self, node_id: str, node_type: str = "File",
                        role: str = "") -> bool:
        if self._graph is None:
            return False
        rel_table = self._rel_table_for(node_type)
        try:
            self._graph.execute(f"""
                MATCH (c:Context {{id: $cid}}), (n:{node_type} {{id: $nid}})
                CREATE (c)-[:{rel_table} {{
                    role: $role,
                    added_at: $at,
                    metadata_json: $mj
                }}]->(n)
            """, {"cid": self.id, "nid": node_id, "role": role,
                   "at": time.time(), "mj": "{}"})
            return True
        except Exception as e:
            logger.warning("add_participant failed: %s", e)
            return False

    def remove_participant(self, node_id: str, node_type: str = "File") -> bool:
        if self._graph is None:
            return False
        rel_table = self._rel_table_for(node_type)
        try:
            rows = self._graph.execute(f"""
                MATCH (c:Context {{id: $cid}})-[r:{rel_table}]->(n:{node_type} {{id: $nid}})
                RETURN count(*) AS cnt
            """, {"cid": self.id, "nid": node_id})
            if not rows or rows[0]["cnt"] == 0:
                return False
            self._graph.execute(f"""
                MATCH (c:Context {{id: $cid}})-[r:{rel_table}]->(n:{node_type} {{id: $nid}})
                DELETE r
            """, {"cid": self.id, "nid": node_id})
            return True
        except Exception:
            return False

    def get_participants(self) -> list[dict]:
        if self._graph is None:
            return []
        results = []
        for ntype in ("File", "Folder", "Layer", "Path", "TaxonomyNode"):
            results.extend(self.get_participants_by_type(ntype))
        return results

    def get_participants_by_type(self, node_type: str) -> list[dict]:
        if self._graph is None:
            return []
        rel_table = self._rel_table_for(node_type)
        try:
            rows = self._graph.execute(f"""
                MATCH (c:Context {{id: $cid}})-[r:{rel_table}]->(n:{node_type})
                RETURN n.id AS node_id, '{node_type}' AS node_type,
                       r.role AS role, r.added_at AS added_at,
                       r.metadata_json AS metadata_json
            """, {"cid": self.id})
            return [
                {"node_id": r["node_id"], "node_type": r["node_type"],
                 "role": r["role"] or "", "added_at": r["added_at"] or 0.0}
                for r in (rows or [])
            ]
        except Exception:
            return []

    def get_all_nodes(self) -> list[dict]:
        return self.get_participants()

    def get_files(self) -> list[dict]:
        return self.get_participants_by_type("File")

    def get_folders(self) -> list[dict]:
        return self.get_participants_by_type("Folder")

    def get_layers(self) -> list[dict]:
        return self.get_participants_by_type("Layer")

    # ── Semantic Relation Management (Spec-compliant) ──

    def add_relation_from_registry(self, sem_registry, rel_type: str, source_id: str,
                                   target_id: str, source_type: str = "File",
                                   target_type: str = "File",
                                   **kwargs) -> str | None:
        """Create a relation AND associate it with this context.
        Matches spec: Context.add_relation(relation_id) — creates the relation
        and stores its ID within the context."""
        rel_id = sem_registry.add_relation(rel_type, source_id, target_id,
                                           source_type=source_type,
                                           target_type=target_type,
                                           context_id=self.id,
                                           **kwargs)
        if rel_id:
            self.relation_ids.append(rel_id)
            self._persist_relation_ids()
        return rel_id

    def add_relation(self, rel_id: str) -> bool:
        """Add an existing relation ID to this context.
        Matches spec line 27: Context.add_relation(relation_id)"""
        if rel_id not in self.relation_ids:
            self.relation_ids.append(rel_id)
            self._persist_relation_ids()
            return True
        return False

    def get_relations(self, sem_registry) -> list[dict]:
        """Fetch all relations stored in this context by their IDs.
        Matches spec line 30: Context.get_relations(semantic_registry)"""
        results = []
        for rid in self.relation_ids:
            rel = sem_registry.get_relation(rid)
            if rel:
                results.append(rel)
        return results

    def remove_relation(self, sem_registry, rel_id: str) -> bool:
        """Remove a relation from this context.
        Matches spec line 28: Context.remove_relation(relation_id)"""
        if rel_id in self.relation_ids:
            self.relation_ids.remove(rel_id)
            self._persist_relation_ids()
            return True
        return False

    def _persist_relation_ids(self):
        if self._graph is None:
            return
        rids = json.dumps(self.relation_ids)
        try:
            self._graph.execute(
                "MATCH (c:Context {id: $id}) SET c.relation_ids = $rids",
                {"id": self.id, "rids": rids},
            )
        except Exception:
            pass

    # ── Query Helpers ──

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "scope": self.scope,
            "tags": self.tags,
            "metadata": self.metadata,
        }

    @staticmethod
    def _rel_table_for(node_type: str) -> str:
        return f"CONTEXT_HAS_{node_type.upper()}"


class ContextRegistry:
    """Global registry for all contexts. Matches spec."""

    def __init__(self, graph):
        self._graph = graph
        self._name_index: dict[str, str] = {}

    def _make_id(self, name: str) -> str:
        return hashlib.sha256(f"context:{name}".encode()).hexdigest()

    def _make_context(self, row: dict) -> Context:
        tags_raw = row.get("tags", "") or ""
        meta_raw = row.get("metadata_json", "") or "{}"
        try:
            meta = json.loads(meta_raw) if isinstance(meta_raw, str) else {}
        except (json.JSONDecodeError, TypeError):
            meta = {}
        rel_ids_raw = row.get("relation_ids", "[]") or "[]"
        try:
            relation_ids = json.loads(rel_ids_raw) if isinstance(rel_ids_raw, str) else []
        except (json.JSONDecodeError, TypeError):
            relation_ids = []
        ctx = Context(
            id=row["id"],
            name=row["name"],
            description=row.get("description", "") or "",
            scope=row.get("scope", "custom") or "custom",
            tags=[t for t in tags_raw.split(",") if t] if isinstance(tags_raw, str) else [],
            metadata=meta,
            relation_ids=relation_ids,
        )
        ctx._graph = self._graph
        return ctx

    def create_context(self, name: str, description: str = "",
                       scope: str = "custom", tags: list[str] | None = None,
                       metadata: dict | None = None) -> Context | None:
        ctx_id = self._make_id(name)
        now = time.time()
        tags_str = ",".join(tags) if tags else ""
        meta_str = json.dumps(metadata or {})
        try:
            self._graph.execute(
                "CREATE (c:Context {"
                "id: $id, "
                "name: $name, "
                "description: $d, "
                "scope: $scope, "
                "tags: $tags, "
                "metadata_json: $mj, "
                "created_at: $ca, "
                "lifecycle_state: $ls, "
                "relation_ids: $rids"
                "})",
                {"id": ctx_id, "name": name, "d": description,
                 "scope": scope, "tags": tags_str, "mj": meta_str,
                 "ca": now, "ls": "active", "rids": "[]"})
        except Exception as e:
            logger.warning("Context create failed (%s): %s", type(e).__name__, e)
            return None
        self._name_index[name] = ctx_id
        ctx = Context(ctx_id, name, description, scope, tags or [], metadata or {}, relation_ids=[])
        ctx._graph = self._graph
        return ctx

    def _row_to_context(self, row: dict) -> Context | None:
        """Convert a flat RETURN row or nested node dict to a Context."""
        if "id" in row:
            return self._make_context(row)
        for key in ("c", "context", "ctx"):
            val = row.get(key)
            if isinstance(val, dict) and "id" in val:
                return self._make_context(val)
        return None

    def _flat_query(self, alias: str, condition: str, params: dict | None = None) -> list[dict]:
        """Execute a MATCH and return flat column values."""
        cols = [
            f"{alias}.id AS id",
            f"{alias}.name AS name",
            f"{alias}.description AS description",
            f"{alias}.scope AS scope",
            f"{alias}.tags AS tags",
            f"{alias}.metadata_json AS metadata_json",
            f"{alias}.lifecycle_state AS lifecycle_state",
            f"{alias}.relation_ids AS relation_ids",
        ]
        return self._graph.execute(
            f"MATCH ({alias}:Context {{{condition}}}) RETURN {', '.join(cols)}",
            params or {},
        )

    def get_context(self, context_id: str) -> Context | None:
        try:
            rows = self._flat_query("c", "id: $id", {"id": context_id})
            if not rows:
                return None
            return self._make_context(rows[0])
        except Exception:
            return None

    def get_context_by_name(self, name: str) -> Context | None:
        ctx_id = self._name_index.get(name)
        if ctx_id:
            return self.get_context(ctx_id)
        try:
            rows = self._flat_query("c", "name: $name", {"name": name})
            if not rows:
                return None
            ctx = self._make_context(rows[0])
            self._name_index[name] = ctx.id
            return ctx
        except Exception:
            return None

    def update_context(self, context_id: str, **kwargs) -> bool:
        allowed = {"description", "tags", "metadata", "scope", "name", "lifecycle_state"}
        set_parts = []
        params = {"id": context_id}
        for k, v in kwargs.items():
            if k not in allowed:
                continue
            if k == "tags":
                set_parts.append("c.tags = $tags")
                params["tags"] = ",".join(v) if v else ""
            elif k == "metadata":
                set_parts.append("c.metadata_json = $mj")
                params["mj"] = json.dumps(v)
            else:
                set_parts.append(f"c.{k} = ${k}")
                params[k] = v
        if not set_parts:
            return False
        set_clause = ", ".join(set_parts)
        try:
            self._graph.execute(
                f"MATCH (c:Context {{id: $id}}) SET {set_clause}",
                params,
            )
            if "name" in kwargs:
                self._name_index[kwargs["name"]] = context_id
            return True
        except Exception:
            return False

    def delete_context(self, context_id: str) -> bool:
        try:
            rows = self._graph.execute(
                "MATCH (c:Context {id: $id}) RETURN c.name AS name",
                {"id": context_id},
            )
            if rows:
                self._name_index.pop(rows[0].get("name", ""), None)
            self._graph.execute(
                "MATCH (c:Context {id: $id}) DETACH DELETE c",
                {"id": context_id},
            )
            return True
        except Exception:
            return False

    def list_contexts(self) -> list[dict]:
        try:
            rows = self._graph.execute(
                "MATCH (c:Context) RETURN c.id AS id, c.name AS name, "
                "c.description AS description, c.scope AS scope, "
                "c.tags AS tags, c.lifecycle_state AS ls "
                "ORDER BY c.created_at"
            )
            return [
                {
                    "id": r["id"],
                    "name": r["name"],
                    "description": r.get("description", "") or "",
                    "scope": r.get("scope", "custom") or "custom",
                    "tags": [t for t in (r.get("tags", "") or "").split(",") if t],
                    "lifecycle_state": r.get("ls", "active") or "active",
                }
                for r in (rows or [])
            ]
        except Exception:
            return []

    def get_contexts_by_scope(self, scope: str) -> list[dict]:
        try:
            rows = self._graph.execute(
                "MATCH (c:Context {scope: $scope}) RETURN c.id AS id, c.name AS name, "
                "c.description AS description, c.scope AS scope, "
                "c.tags AS tags, c.lifecycle_state AS ls",
                {"scope": scope},
            )
            return [
                {
                    "id": r["id"],
                    "name": r["name"],
                    "description": r.get("description", "") or "",
                    "scope": r.get("scope", "custom") or "custom",
                    "tags": [t for t in (r.get("tags", "") or "").split(",") if t],
                    "lifecycle_state": r.get("ls", "active") or "active",
                }
                for r in (rows or [])
            ]
        except Exception:
            return []
