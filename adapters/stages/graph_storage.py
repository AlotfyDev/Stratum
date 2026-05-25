"""Graph storage stage — stores artifacts/items as nodes in a graph database."""

from __future__ import annotations

import hashlib
import logging

import numpy as np

from adapters.interfaces import GraphDBAdapter
from adapters.pipeline import ProcessingUnit, Stage


def _normalize(source_path: str) -> str:
    normalized = source_path.replace("\\", "/").rstrip("/")
    return normalized.lower() if normalized else "/"

logger = logging.getLogger(__name__)


class _GraphStorageUnit(ProcessingUnit):
    def __init__(self, graph: GraphDBAdapter, dimension: int, mode: str = "incremental") -> None:
        self._graph = graph
        self._dimension = dimension
        self._mode = mode
        self._tables: set[str] = set()

    def process(self, payload: dict, /) -> dict:
        if self._mode == "recreate":
            rows = self._graph.execute("CALL show_tables() RETURN *")
            for row in rows:
                tbl_name = row.get("name") or (list(row.values())[1] if isinstance(row, dict) else row)
                if tbl_name:
                    try:
                        self._graph.execute(f"DROP TABLE IF EXISTS {tbl_name}")
                    except:
                        pass
            self._tables.clear()

        if "artifacts" in payload:
            artifacts = payload["artifacts"]
            embeddings: np.ndarray = payload.get("embeddings", np.array([]))
            for i, artifact in enumerate(artifacts):
                try:
                    table = artifact.artifact_type
                    if table not in self._tables:
                        schema = {
                            "id": "INT64",
                            "text": "STRING",
                            "artifact_type": "STRING",
                            "label": "STRING",
                            "embedding": f"FLOAT[{self._dimension}]",
                            "lifecycle_state": "STRING",
                            "source_path": "STRING",
                        }
                        self._graph.create_node_table(table, schema, "id")
                        self._tables.add(table)
                    else:
                        for col in ("lifecycle_state", "source_path"):
                            try:
                                self._graph.execute(f"ALTER TABLE {table} ADD COLUMN {col} STRING")
                            except:
                                pass
                    source_path = artifact.metadata.get("source_path", "")
                    source_path_norm = _normalize(source_path)
                    id_ = int(
                        hashlib.sha256(
                            f"{source_path}:{artifact.line_span}:{artifact.parser_name}".encode()
                        ).hexdigest(),
                        16,
                    ) % (2**63 - 1)
                    emb = embeddings[i].tolist() if i < len(embeddings) else [0.0] * self._dimension
                    existing = self._graph.execute(
                        f"MATCH (n:{table} {{id: $id}}) RETURN count(*) AS cnt",
                        {"id": id_},
                    )
                    if existing[0]["cnt"] > 0:
                        self._graph.update_node(table, id_, {
                            "text": artifact.content,
                            "artifact_type": artifact.artifact_type,
                            "label": artifact.artifact_type,
                            "embedding": emb,
                            "lifecycle_state": "active",
                            "source_path": source_path_norm,
                        })
                    else:
                        self._graph.insert_node(table, {
                            "id": id_,
                            "text": artifact.content,
                            "artifact_type": artifact.artifact_type,
                            "label": artifact.artifact_type,
                            "embedding": emb,
                            "lifecycle_state": "active",
                            "source_path": source_path_norm,
                        })
                except (RuntimeError, OSError) as e:
                    logger.warning("Graph storage write error (artifact %d): %s", i, e)
            return payload
        items = payload["items"]
        embeddings: np.ndarray = payload["embeddings"]
        for i, item in enumerate(items):
            try:
                table = item["label"]
                if table not in self._tables:
                    schema = {
                        "id": "INT64",
                        "text": "STRING",
                        "label": "STRING",
                        "embedding": f"FLOAT[{self._dimension}]",
                        "lifecycle_state": "STRING",
                        "source_path": "STRING",
                    }
                    self._graph.create_node_table(table, schema, "id")
                    self._tables.add(table)
                else:
                    for col in ("lifecycle_state", "source_path"):
                        try:
                            self._graph.execute(f"ALTER TABLE {table} ADD COLUMN {col} STRING")
                        except:
                            pass
                source_path_norm = _normalize(item.get("path", ""))
                existing = self._graph.execute(
                    f"MATCH (n:{table} {{id: $id}}) RETURN count(*) AS cnt",
                    {"id": item["id"]},
                )
                if existing[0]["cnt"] > 0:
                    self._graph.update_node(table, item["id"], {
                        "text": item["text"],
                        "label": item["label"],
                        "embedding": embeddings[i].tolist(),
                        "lifecycle_state": "active",
                        "source_path": source_path_norm,
                    })
                else:
                    self._graph.insert_node(table, {
                        "id": item["id"],
                        "text": item["text"],
                        "label": item["label"],
                        "embedding": embeddings[i].tolist(),
                        "lifecycle_state": "active",
                        "source_path": source_path_norm,
                    })
            except (RuntimeError, OSError) as e:
                logger.warning("Graph storage write error (item %d): %s", i, e)
        return payload


class _GraphStorageStage(Stage):
    def __init__(self, graph: GraphDBAdapter, dimension: int, mode: str = "incremental") -> None:
        super().__init__("graph_storage", [_GraphStorageUnit(graph, dimension, mode)])

    def execute(self, payload: dict, /) -> dict:
        for unit in self.units:
            payload = unit.process(payload)
        return payload
