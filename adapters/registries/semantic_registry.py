import json


class SemanticRelationRegistry:
    """
    Global registry for all semantic relations across all nodes.
    Matches the spec from 05_semantic_relations.md.
    """

    def __init__(self, graph):
        self._graph = graph
        self._custom_tables: dict[str, dict] = {}

    def register_relation_type(self, name: str, from_type: str = "File", to_type: str = "File") -> str:
        normalized = name.upper().replace(" ", "_")
        if from_type == "Folder" and to_type == "File":
            table = "SEMANTIC_CONTAINMENT"
        elif from_type == "File" and to_type == "File":
            table = "SEMANTIC_RELATION"
        else:
            table = f"SEMANTIC_CUSTOM_{normalized}"
            props = {
                "relation_type": "STRING DEFAULT ''",
                "direction": "STRING DEFAULT 'outbound'",
                "confidence": "DOUBLE DEFAULT 0.0",
                "description": "STRING DEFAULT ''",
                "tags": "STRING DEFAULT ''",
                "metadata_json": "STRING DEFAULT '{}'",
                "source": "STRING DEFAULT 'auto'",
                "context_id": "STRING DEFAULT ''",
            }
            try:
                self._graph.create_rel_table(table, from_type, to_type, props)
            except RuntimeError:
                try:
                    self._graph.execute(f"DROP TABLE {table}")
                    self._graph.create_rel_table(table, from_type, to_type, props)
                except RuntimeError:
                    pass
        self._custom_tables[name] = {"table": table, "from": from_type, "to": to_type}
        return table

    def _resolve_table(self, rel_type: str, source_type: str = "File", target_type: str = "File") -> str:
        if rel_type in self._custom_tables:
            return self._custom_tables[rel_type]["table"]
        self.register_relation_type(rel_type, source_type, target_type)
        return self._custom_tables[rel_type]["table"]

    @staticmethod
    def _row_to_relation(row: dict) -> dict:
        return {
            "relation_type": row.get("relation_type", ""),
            "source_id": row.get("source_id", ""),
            "target_id": row.get("target_id", ""),
            "direction": row.get("direction", "outbound"),
            "confidence": row.get("confidence", 0.0),
            "description": row.get("description", ""),
            "tags": row.get("tags", ""),
            "metadata_json": row.get("metadata_json", "{}"),
            "source": row.get("source", "auto"),
        }

    def add_relation(self, rel_type: str, source_id: str, target_id: str,
                     source_type: str = "File", target_type: str = "File",
                     direction: str = "outbound",
                     confidence: float = 1.0, description: str = "",
                     tags: list[str] | None = None,
                     metadata: dict | None = None,
                     source: str = "auto",
                     context_id: str = "") -> str | None:
        table = self._resolve_table(rel_type, source_type, target_type)
        tags_str = ",".join(tags) if tags else ""
        meta_str = json.dumps(metadata or {})
        try:
            self._graph.execute(f"""
                MATCH (a:{source_type} {{id: $sid}}), (b:{target_type} {{id: $tid}})
                CREATE (a)-[:{table} {{
                    relation_type: $rt,
                    direction: $dir,
                    confidence: $cf,
                    description: $d,
                    tags: $tags,
                    metadata_json: $mj,
                    source: $s,
                    context_id: $cid
                }}]->(b)
            """, {
                "sid": source_id, "tid": target_id, "rt": rel_type,
                "dir": direction, "cf": confidence, "d": description,
                "tags": tags_str, "mj": meta_str, "s": source,
                "cid": context_id,
            })
            rel_id = f"{rel_type}:{source_id}:{target_id}"
            return rel_id
        except Exception:
            return None

    def register(self, rel_type: str, source_id: str, target_id: str,
                 source_type: str = "File", target_type: str = "File",
                 confidence: float = 1.0, description: str = "", source: str = "auto") -> str | None:
        return self.add_relation(
            rel_type, source_id, target_id,
            source_type=source_type, target_type=target_type,
            direction="outbound", confidence=confidence,
            description=description, source=source,
        )

    def remove_relation(self, rel_type: str, source_id: str, target_id: str,
                        source_type: str = "File", target_type: str = "File") -> bool:
        info = self._custom_tables.get(rel_type)
        if not info:
            return False
        table = info["table"]
        try:
            self._graph.execute(f"""
                MATCH (a:{source_type} {{id: $sid}})-[r:{table}]->(b:{target_type} {{id: $tid}})
                DELETE r
            """, {"sid": source_id, "tid": target_id})
            return True
        except Exception:
            return False

    def _query_rel_table_outbound(self, table: str, node_id: str, from_type: str, to_type: str,
                                  rel_type: str | None = None) -> list[dict]:
        if rel_type:
            rows = self._graph.execute(f"""
                MATCH (a:{from_type})-[r:{table}]->(b:{to_type})
                WHERE a.id = $nid AND r.relation_type = $rt
                RETURN a.id AS source_id, b.id AS target_id,
                       r.relation_type AS relation_type, r.direction AS direction,
                       r.confidence AS confidence, r.description AS description,
                       r.tags AS tags, r.metadata_json AS metadata_json,
                       r.source AS source
            """, {"nid": node_id, "rt": rel_type}) or []
        else:
            rows = self._graph.execute(f"""
                MATCH (a:{from_type})-[r:{table}]->(b:{to_type})
                WHERE a.id = $nid
                RETURN a.id AS source_id, b.id AS target_id,
                       r.relation_type AS relation_type, r.direction AS direction,
                       r.confidence AS confidence, r.description AS description,
                       r.tags AS tags, r.metadata_json AS metadata_json,
                       r.source AS source
            """, {"nid": node_id}) or []
        return [self._row_to_relation(r) for r in rows]

    def _query_rel_table_inbound(self, table: str, node_id: str, from_type: str, to_type: str,
                                 rel_type: str | None = None) -> list[dict]:
        if rel_type:
            rows = self._graph.execute(f"""
                MATCH (a:{from_type})-[r:{table}]->(b:{to_type})
                WHERE b.id = $nid AND r.relation_type = $rt
                RETURN a.id AS source_id, b.id AS target_id,
                       r.relation_type AS relation_type, r.direction AS direction,
                       r.confidence AS confidence, r.description AS description,
                       r.tags AS tags, r.metadata_json AS metadata_json,
                       r.source AS source
            """, {"nid": node_id, "rt": rel_type}) or []
        else:
            rows = self._graph.execute(f"""
                MATCH (a:{from_type})-[r:{table}]->(b:{to_type})
                WHERE b.id = $nid
                RETURN a.id AS source_id, b.id AS target_id,
                       r.relation_type AS relation_type, r.direction AS direction,
                       r.confidence AS confidence, r.description AS description,
                       r.tags AS tags, r.metadata_json AS metadata_json,
                       r.source AS source
            """, {"nid": node_id}) or []
        return [self._row_to_relation(r) for r in rows]

    def _query_all_tables_outbound(self, node_id: str, rel_type: str | None = None) -> list[dict]:
        results = []
        results.extend(self._query_rel_table_outbound("SEMANTIC_RELATION", node_id, "File", "File", rel_type))
        results.extend(self._query_rel_table_outbound("SEMANTIC_CONTAINMENT", node_id, "Folder", "File", rel_type))
        for name, info in self._custom_tables.items():
            t = info["table"]
            if t not in ("SEMANTIC_RELATION", "SEMANTIC_CONTAINMENT"):
                try:
                    results.extend(self._query_rel_table_outbound(t, node_id, info["from"], info["to"], rel_type))
                except Exception:
                    pass
        return results

    def _query_all_tables_inbound(self, node_id: str, rel_type: str | None = None) -> list[dict]:
        results = []
        results.extend(self._query_rel_table_inbound("SEMANTIC_RELATION", node_id, "File", "File", rel_type))
        results.extend(self._query_rel_table_inbound("SEMANTIC_CONTAINMENT", node_id, "Folder", "File", rel_type))
        for name, info in self._custom_tables.items():
            t = info["table"]
            if t not in ("SEMANTIC_RELATION", "SEMANTIC_CONTAINMENT"):
                try:
                    results.extend(self._query_rel_table_inbound(t, node_id, info["from"], info["to"], rel_type))
                except Exception:
                    pass
        return results

    def get_relations_from_node(self, node_id: str, node_type: str = "File") -> list[dict]:
        return self._query_all_tables_outbound(node_id)

    def get_relations_to_node(self, node_id: str, node_type: str = "File") -> list[dict]:
        return self._query_all_tables_inbound(node_id)

    def get_connected_nodes(self, node_id: str, node_type: str = "File") -> list[str]:
        connected: set[str] = set()
        for r in self._query_all_tables_outbound(node_id):
            connected.add(r["target_id"])
        for r in self._query_all_tables_inbound(node_id):
            connected.add(r["source_id"])
        return list(connected)

    def get_relations_by_type(self, rel_type: str) -> list[dict]:
        results = []
        tables_queried = set()
        for name, info in self._custom_tables.items():
            t = info["table"]
            if t in tables_queried:
                continue
            tables_queried.add(t)
            try:
                rows = self._graph.execute(f"""
                    MATCH (a:{info["from"]})-[r:{t}]->(b:{info["to"]})
                    WHERE r.relation_type = $rt
                    RETURN a.id AS source_id, b.id AS target_id,
                           r.relation_type AS relation_type, r.direction AS direction,
                           r.confidence AS confidence, r.description AS description,
                           r.tags AS tags, r.metadata_json AS metadata_json,
                           r.source AS source
                """, {"rt": rel_type}) or []
                results.extend(self._row_to_relation(r) for r in rows)
            except Exception:
                pass
        return results

    def get_relation(self, relation_id: str) -> dict | None:
        parts = relation_id.split(":", 2)
        if len(parts) == 3:
            rel_type, source_id, target_id = parts
        else:
            return None
        rels = self.get_relations_by_type(rel_type)
        for r in rels:
            if r["source_id"] == source_id and r["target_id"] == target_id:
                return r
        return None

    def get_for_file(self, file_id: str) -> list[dict]:
        return self._query_all_tables_outbound(file_id) + self._query_all_tables_inbound(file_id)

    def find_path(self, source_id: str, target_id: str, max_depth: int = 10,
                  rel_type: str | None = None) -> list | None:
        visited = {source_id}
        queue = [[source_id]]
        while queue and len(visited) < 1000:
            path = queue.pop(0)
            last = path[-1]
            neighbors = self._get_neighbors(last, rel_type)
            for nid in neighbors:
                if nid == target_id:
                    return path + [nid]
                if nid not in visited and len(path) < max_depth:
                    visited.add(nid)
                    queue.append(path + [nid])
        return None

    def _get_neighbors(self, node_id: str, rel_type: str | None = None) -> list[str]:
        neighbors: set[str] = set()
        for r in self._query_all_tables_outbound(node_id, rel_type):
            neighbors.add(r["target_id"])
        for r in self._query_all_tables_inbound(node_id, rel_type):
            neighbors.add(r["source_id"])
        return list(neighbors)

    def _all_tables(self) -> list[tuple[str, str, str]]:
        tables = [("SEMANTIC_RELATION", "File", "File"), ("SEMANTIC_CONTAINMENT", "Folder", "File")]
        for name, info in self._custom_tables.items():
            t = info["table"]
            if t not in ("SEMANTIC_RELATION", "SEMANTIC_CONTAINMENT"):
                tables.append((t, info["from"], info["to"]))
        return tables

    @staticmethod
    def _get_labels_for_table(table: str) -> tuple[str, str]:
        mapping = {
            "SEMANTIC_RELATION": ("File", "File"),
            "SEMANTIC_CONTAINMENT": ("Folder", "File"),
        }
        if table in mapping:
            return mapping[table]
        return ("File", "File")

    def get_subgraph(self, context) -> list[dict]:
        """Extract relations that belong to a specific context.
        Matches spec line 92-94 from 05_semantic_relations.md."""
        if hasattr(context, 'get_relations'):
            return context.get_relations(self)
        context_id = context.id if hasattr(context, 'id') else str(context)
        results = []
        for table, from_lbl, to_lbl in self._all_tables():
            try:
                rows = self._graph.execute(f"""
                    MATCH (a:{from_lbl})-[r:{table}]->(b:{to_lbl})
                    WHERE r.context_id = $cid
                    RETURN a.id AS source_id, b.id AS target_id,
                           r.relation_type AS relation_type, r.direction AS direction,
                           r.confidence AS confidence, r.description AS description,
                           r.tags AS tags, r.metadata_json AS metadata_json,
                           r.source AS source
                """, {"cid": context_id})
                results.extend(self._row_to_relation(r) for r in (rows or []))
            except Exception:
                pass
        return results

    def reverse(self, relation: dict) -> dict:
        return {
            **relation,
            "source_id": relation["target_id"],
            "target_id": relation["source_id"],
            "direction": "inbound" if relation.get("direction") == "outbound" else "outbound",
        }
