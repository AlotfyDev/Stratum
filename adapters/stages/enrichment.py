"""Enrichment stage — enriches content text with context/relation/layer metadata before embedding."""

from __future__ import annotations

import logging

from adapters.pipeline import ProcessingUnit, Stage

logger = logging.getLogger(__name__)


class _EnrichUnit(ProcessingUnit):
    """Enriches text with structural metadata for better semantic embeddings."""

    def __init__(self, graph, dimension: int = 384):
        self._graph = graph
        self._dimension = dimension

    def process(self, payload: dict, /) -> dict:
        if "artifacts" in payload:
            self._enrich_artifacts(payload["artifacts"])
        elif "items" in payload:
            self._enrich_items(payload["items"])
        payload["enriched"] = True
        return payload

    def _enrich_artifacts(self, artifacts: list) -> None:
        for artifact in artifacts:
            if hasattr(artifact, 'path_hash'):
                meta = self._get_metadata(artifact.path_hash)
                if meta:
                    artifact.content = self._build_enriched_text(artifact.content, meta)

    def _enrich_items(self, items: list[dict]) -> None:
        for item in items:
            source_path = item.get("source_path", "")
            if not source_path:
                continue
            import hashlib
            norm = source_path.replace("\\", "/").lower()
            ph = hashlib.sha256(norm.encode()).hexdigest()
            meta = self._get_metadata(ph)
            if meta:
                item["text"] = self._build_enriched_text(item.get("text", ""), meta)

    def _get_metadata(self, path_hash: str) -> dict | None:
        """Query Kuzu for context/relation/layer metadata about this path."""
        meta = {}

        try:
            ctxs = self._graph.execute("""
                MATCH (p:Path {path_hash: $ph})<-[:FILE_HAS_PATH|FOLDER_HAS_PATH]-(n)
                OPTIONAL MATCH (c:Context)-[:CONTEXT_HAS_FILE|CONTEXT_HAS_FOLDER]->(n)
                RETURN COLLECT(DISTINCT c.name) AS context_names
            """, {"ph": path_hash})
            if ctxs and ctxs[0].get("context_names"):
                meta["contexts"] = [n for n in ctxs[0]["context_names"] if n]
        except Exception:
            pass

        try:
            rels = self._graph.execute("""
                MATCH (p:Path {path_hash: $ph})<-[:FILE_HAS_PATH]-(f:File)
                OPTIONAL MATCH (f)-[r:SEMANTIC_RELATION]->(target:File)
                RETURN COLLECT(DISTINCT {type: r.relation_type, target: target.name}) AS relations
            """, {"ph": path_hash})
            if rels and rels[0].get("relations"):
                meta["relations"] = [r for r in rels[0]["relations"] if r.get("type")]
        except Exception:
            pass

        try:
            layers = self._graph.execute("""
                MATCH (p:Path {path_hash: $ph})<-[:LAYER_HAS_PATH]-(l:Layer)
                RETURN l.level AS level, l.file_count AS file_count,
                       l.folder_count AS folder_count, l.total_size AS total_size
            """, {"ph": path_hash})
            if layers and layers[0].get("level") is not None:
                meta["layer"] = {
                    "level": layers[0]["level"],
                    "file_count": layers[0]["file_count"],
                    "folder_count": layers[0]["folder_count"],
                    "total_size": layers[0]["total_size"],
                }
        except Exception:
            pass

        try:
            sibs = self._graph.execute("""
                MATCH (p:Path {path_hash: $ph})<-[:FILE_HAS_PATH]-(f:File)
                OPTIONAL MATCH (f)-[:FILE_SIBLING_OF]-(sib:File)
                RETURN COLLECT(DISTINCT sib.name) AS sibling_names
            """, {"ph": path_hash})
            if sibs and sibs[0].get("sibling_names"):
                names = [n for n in sibs[0]["sibling_names"] if n]
                if names:
                    meta["siblings"] = names
        except Exception:
            pass

        return meta if meta else None

    def _build_enriched_text(self, original_text: str, meta: dict) -> str:
        """Build enriched text with context/relation/layer metadata prepended."""
        parts = []

        if meta.get("contexts"):
            parts.append(f"[CONTEXTS: {', '.join(meta['contexts'])}]")

        if meta.get("relations"):
            rel_strs = [f"{r['type']}->{r['target']}" for r in meta['relations']]
            parts.append(f"[RELATIONS: {', '.join(rel_strs)}]")

        if meta.get("layer"):
            l = meta["layer"]
            parts.append(f"[LAYER: {l['level']} files={l['file_count']} folders={l['folder_count']} size={l['total_size']}]")

        if meta.get("siblings"):
            parts.append(f"[SIBLINGS: {', '.join(meta['siblings'])}]")

        if not parts:
            return original_text

        enriched = " ".join(parts) + "\n" + original_text
        return enriched


class EnrichmentStage(Stage):
    """Prepends context/relation/layer metadata to text before embedding."""

    def __init__(self, graph, dimension: int = 384) -> None:
        super().__init__("enrich", [_EnrichUnit(graph, dimension)])

    def execute(self, payload: dict, /) -> dict:
        for unit in self.units:
            payload = unit.process(payload)
        return payload
