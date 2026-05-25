"""
Stratum MCP Server — Model Context Protocol interface for the Stratum
File System Graph Engine. Exposes 31 tools across 7 categories.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any

import numpy as np

from mcp.server.fastmcp import FastMCP
from adapters.factory import AdapterFactory
from adapters.graph import KuzuGraphAdapter
from adapters.interfaces import EmbeddingAdapter
from adapters.vector_index import FaissVectorIndexAdapter
from adapters.queries.combined import CombinedQuery
from adapters.queries.bidirectional import BiDirectionalQuery
from adapters.registries.context_registry import ContextRegistry
from adapters.registries.semantic_registry import SemanticRelationRegistry
from adapters.reports.distribution import DistributionReporter
from adapters.pipelines.path import PathPipeline
from adapters.pipelines.content import IngestionPipeline
from adapters.pipelines.taxonomy import TaxonomyIngestionPipeline
from adapters.stages.git_sync import GitignoreStage, GitStageUntrackedStage, GitCommitStage
from adapters.stages.load import DiskFileLoader, DirectoryLoader
from adapters.stages.taxonomy_load import TaxonomyLoader
from taxonomy.core import TaxonomyGraph

logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")

mcp = FastMCP("Stratum")


class ZeroEmbedder(EmbeddingAdapter):
    @property
    def dimension(self) -> int:
        return 384

    @property
    def model_name(self) -> str:
        return "zero-stub"

    def embed(self, texts: list[str]) -> np.ndarray:
        return np.zeros((len(texts), 384), dtype=np.float32)

    def embed_query(self, text: str) -> np.ndarray:
        return np.zeros(384, dtype=np.float32)


def _fmt_json(obj: Any) -> str:
    return json.dumps(obj, indent=2, default=str, ensure_ascii=False)


def _success(data: Any) -> str:
    return _fmt_json({"success": True, "data": data})


def _error(message: str) -> str:
    return _fmt_json({"success": False, "error": message})


def _get_graph(db_path: str = ":memory:") -> KuzuGraphAdapter:
    return KuzuGraphAdapter(db_path)


def _get_embedder() -> EmbeddingAdapter:
    try:
        return AdapterFactory.create_embedding()
    except Exception:
        return ZeroEmbedder()


def _get_vector_index(path: str | None) -> FaissVectorIndexAdapter | None:
    if path and os.path.exists(path):
        idx = FaissVectorIndexAdapter(384, "ip")
        idx.load(path)
        return idx
    return None


# ──────────────────────────────────────────────
# Configuration & Status
# ──────────────────────────────────────────────


@mcp.tool()
def stratum_status(db_path: str = ":memory:", vector_index_path: str | None = None) -> str:
    """Overall system status — graph connectivity, vector index, embedding, table count."""
    try:
        graph = _get_graph(db_path)
        info: dict[str, Any] = {
            "db": db_path,
            "vector_index": vector_index_path,
        }
        try:
            tables = graph.execute("CALL show_tables() RETURN *")
            info["graph_connected"] = True
            info["table_count"] = len(tables) if tables else 0
        except Exception:
            info["graph_connected"] = False

        try:
            vi = _get_vector_index(vector_index_path)
            info["vector_index_size"] = vi.size if vi else 0
        except Exception:
            info["vector_index_size"] = 0

        try:
            embedder = _get_embedder()
            info["embedder"] = embedder.model_name
            info["embedding_dimension"] = embedder.dimension
        except Exception:
            info["embedder"] = "unavailable"

        return _success(info)
    except Exception as e:
        return _error(str(e))


@mcp.tool()
def execute_cypher(cypher: str, db_path: str = ":memory:") -> str:
    """Execute an arbitrary Cypher query against the Kuzu graph database."""
    try:
        graph = _get_graph(db_path)
        rows = graph.execute(cypher) or []
        return _success(rows)
    except Exception as e:
        return _error(str(e))


# ──────────────────────────────────────────────
# Scan / Ingest
# ──────────────────────────────────────────────


@mcp.tool()
def scan_path(
    entry_point: str,
    db_path: str = ":memory:",
    patterns: str = "",
    no_embed: bool = True,
) -> str:
    """Scan a directory tree, create Path/Folder/File/Layer nodes in Kuzu."""
    try:
        graph = _get_graph(db_path)
        embedder = None if no_embed else _get_embedder()
        pattern_set = set(p.strip() for p in patterns.split(",")) if patterns else None
        pipeline = PathPipeline(graph=graph, embedder=embedder, file_patterns=pattern_set)
        result = pipeline.run({"entry_point_path": entry_point, "mode": "incremental"})
        return _success(result)
    except Exception as e:
        return _error(str(e))


@mcp.tool()
def ingest_content(
    source: str | None = None,
    items: str | None = None,
    mode: str = "incremental",
    db_path: str = ":memory:",
    vector_index_path: str | None = None,
) -> str:
    """Ingest content files — load, parse, enrich, embed, store."""
    try:
        graph = _get_graph(db_path)
        embedder = _get_embedder()
        vi = _get_vector_index(vector_index_path) or FaissVectorIndexAdapter(384, "ip")
        loader = DiskFileLoader() if source else None
        pipeline = IngestionPipeline(
            embedder=embedder, graph=graph, vector_index=vi,
            loader=loader, mode=mode,
        )
        if source:
            result = pipeline.run(source=source)
        elif items:
            parsed = json.loads(items) if isinstance(items, str) else items
            result = pipeline.run(items=parsed)
        else:
            return _error("provide source or items")
        return _success(result)
    except Exception as e:
        return _error(str(e))


@mcp.tool()
def ingest_taxonomy(
    source: str | None = None,
    mode: str = "recreate",
    db_path: str = ":memory:",
    vector_index_path: str | None = None,
) -> str:
    """Ingest taxonomy graph — TaxonomyNode + enum + edge tables."""
    try:
        graph = _get_graph(db_path)
        embedder = _get_embedder()
        vi = _get_vector_index(vector_index_path) or FaissVectorIndexAdapter(384, "ip")
        pipeline = TaxonomyIngestionPipeline(
            embedder=embedder, graph=graph, vector_index=vi,
            loader=TaxonomyLoader() if source else None,
            mode=mode,
        )
        tax_graph = TaxonomyGraph()
        if source:
            tax_graph.load(source)
        result = pipeline.run(source=tax_graph if source else None)
        return _success(result)
    except Exception as e:
        return _error(str(e))


@mcp.tool()
def stratum_init(
    db: str = "./stratum.db",
    vector_dimension: int = 384,
    vector_metric: str = "ip",
    checkpoint: str = "./cache_checkpoint",
) -> str:
    """Initialize a Stratum project — create node/rel tables and empty vector index."""
    try:
        os.makedirs(os.path.dirname(db) if os.path.dirname(db) else ".", exist_ok=True)
        graph = KuzuGraphAdapter(db)
        schemas = {
            "Path": {
                "id": "STRING", "path_str": "STRING", "path_hash": "STRING",
                "absolute_path": "STRING", "relative_path": "STRING",
                "depth": "INT64", "lifecycle_state": "STRING DEFAULT 'active'",
            },
            "Folder": {
                "id": "STRING", "name": "STRING", "path_hash": "STRING",
                "is_entry_point": "BOOL DEFAULT false",
                "lifecycle_state": "STRING DEFAULT 'active'",
                "is_gitignored": "BOOL DEFAULT false",
                "embedding": f"FLOAT[{vector_dimension}]",
            },
            "File": {
                "id": "STRING", "name": "STRING", "path_hash": "STRING",
                "extension": "STRING", "file_size": "INT64",
                "lifecycle_state": "STRING DEFAULT 'active'",
                "is_gitignored": "BOOL DEFAULT false",
                "modified_time": "INT64 DEFAULT 0",
                "embedding": f"FLOAT[{vector_dimension}]",
            },
            "Layer": {
                "id": "STRING", "name": "STRING", "level": "INT64",
                "path_hash": "STRING DEFAULT ''", "label": "STRING DEFAULT ''",
                "file_count": "INT64 DEFAULT 0", "folder_count": "INT64 DEFAULT 0",
                "total_size": "INT64 DEFAULT 0",
                "lifecycle_state": "STRING DEFAULT 'active'",
                "embedding": f"FLOAT[{vector_dimension}]",
            },
            "Context": {
                "id": "STRING", "name": "STRING", "description": "STRING DEFAULT ''",
                "scope": "STRING DEFAULT 'custom'", "tags": "STRING DEFAULT ''",
                "metadata_json": "STRING DEFAULT '{}'",
                "created_at": "DOUBLE", "lifecycle_state": "STRING DEFAULT 'active'",
                "relation_ids": "STRING DEFAULT '[]'",
            },
            "TaxonomyNode": {
                "id": "STRING", "name": "STRING", "node_type": "STRING DEFAULT ''",
                "source_file": "STRING DEFAULT ''", "path_hash": "STRING DEFAULT ''",
                "lifecycle_state": "STRING DEFAULT 'active'",
            },
        }
        created = []
        for name, schema in schemas.items():
            try:
                graph.create_node_table(name, schema, "id")
                created.append(name)
            except RuntimeError as e:
                if "already exists" not in str(e):
                    created.append(f"{name}(exists)")
        rel_tables = [
            ("FILE_HAS_PATH", "File", "Path", {"path_hash": "STRING"}),
            ("FOLDER_HAS_PATH", "Folder", "Path", {"path_hash": "STRING"}),
            ("LAYER_HAS_PATH", "Layer", "Path", {}),
            ("FOLDER_CONTAINS_FOLDER", "Folder", "Folder", {}),
            ("FOLDER_CONTAINS_FILE", "Folder", "File", {}),
            ("FOLDER_SIBLING_OF", "Folder", "Folder", {}),
            ("FILE_SIBLING_OF", "File", "File", {}),
            ("SEMANTIC_RELATION", "File", "File", {
                "relation_type": "STRING DEFAULT ''", "direction": "STRING DEFAULT 'outbound'",
                "confidence": "DOUBLE DEFAULT 0.0", "description": "STRING DEFAULT ''",
                "tags": "STRING DEFAULT ''", "metadata_json": "STRING DEFAULT '{}'",
                "source": "STRING DEFAULT 'auto'", "context_id": "STRING DEFAULT ''",
            }),
            ("SEMANTIC_CONTAINMENT", "Folder", "File", {
                "relation_type": "STRING DEFAULT ''", "direction": "STRING DEFAULT 'outbound'",
                "confidence": "DOUBLE DEFAULT 0.0", "description": "STRING DEFAULT ''",
                "tags": "STRING DEFAULT ''", "metadata_json": "STRING DEFAULT '{}'",
                "source": "STRING DEFAULT 'auto'", "context_id": "STRING DEFAULT ''",
            }),
        ]
        for name, src, dst, props in rel_tables:
            try:
                graph.create_rel_table(name, src, dst, props)
            except RuntimeError:
                pass

        context_rels = [
            ("CONTEXT_HAS_FILE", "Context", "File", {"role": "STRING DEFAULT ''", "added_at": "DOUBLE", "metadata_json": "STRING DEFAULT '{}'"},),
            ("CONTEXT_HAS_FOLDER", "Context", "Folder", {"role": "STRING DEFAULT ''", "added_at": "DOUBLE", "metadata_json": "STRING DEFAULT '{}'"},),
            ("CONTEXT_HAS_LAYER", "Context", "Layer", {"role": "STRING DEFAULT ''", "added_at": "DOUBLE", "metadata_json": "STRING DEFAULT '{}'"},),
            ("CONTEXT_HAS_PATH", "Context", "Path", {"role": "STRING DEFAULT ''", "added_at": "DOUBLE", "metadata_json": "STRING DEFAULT '{}'"},),
            ("CONTEXT_HAS_TAXONOMYNODE", "Context", "TaxonomyNode", {"role": "STRING DEFAULT ''", "added_at": "DOUBLE", "metadata_json": "STRING DEFAULT '{}'"},),
            ("FILE_HAS_TAXONOMYNODE", "File", "TaxonomyNode", {}),
            ("FOLDER_HAS_TAXONOMYNODE", "Folder", "TaxonomyNode", {}),
        ]
        for name, src, dst, props in context_rels:
            try:
                graph.create_rel_table(name, src, dst, props)
            except RuntimeError:
                pass

        vi = FaissVectorIndexAdapter(vector_dimension, vector_metric)
        vi_path = os.path.join(os.path.dirname(db) or ".", f"vector_index_{vector_dimension}.faiss")
        vi.save(vi_path)
        graph.close()
        return _success({"created_tables": created, "vector_index": vi_path})
    except Exception as e:
        return _error(str(e))


# ──────────────────────────────────────────────
# Query
# ──────────────────────────────────────────────


@mcp.tool()
def combined_query(
    cypher: str | None = None,
    semantic: str | None = None,
    mode: str = "intersect",
    limit: int = 20,
    db_path: str = ":memory:",
    vector_index_path: str | None = None,
) -> str:
    """Hybrid Cypher + semantic search with intersect/union/rank merge modes."""
    try:
        graph = _get_graph(db_path)
        vi = _get_vector_index(vector_index_path)
        if not vi:
            return _error("no vector index available")
        embedder = _get_embedder()
        cq = CombinedQuery(graph, vi, embedder)
        results = cq.query(cypher=cypher, semantic=semantic, merge_mode=mode, limit=limit)
        return _success([r.__dict__ for r in results])
    except Exception as e:
        return _error(str(e))


@mcp.tool()
def semantic_query(
    text: str,
    k: int = 5,
    db_path: str = ":memory:",
    vector_index_path: str | None = None,
) -> str:
    """Embed a natural-language query and search the vector index."""
    try:
        vi = _get_vector_index(vector_index_path)
        if not vi:
            return _error("no vector index available")
        embedder = _get_embedder()
        vector = embedder.embed_query(text)
        indices, distances = vi.search(np.array([vector]), k)
        return _success({
            "query": text,
            "results": [
                {"index": int(idx), "distance": float(dist)}
                for idx, dist in zip(indices, distances)
            ],
        })
    except Exception as e:
        return _error(str(e))


@mcp.tool()
def content_for_taxonomy(taxonomy_node_id: str, db_path: str = ":memory:") -> str:
    """Find content nodes linked to a taxonomy node."""
    try:
        graph = _get_graph(db_path)
        bq = BiDirectionalQuery(graph)
        results = bq.content_for_taxonomy(taxonomy_node_id)
        return _success(results)
    except Exception as e:
        return _error(str(e))


@mcp.tool()
def taxonomy_for_content(content_id: int, content_table: str, db_path: str = ":memory:") -> str:
    """Find taxonomy nodes linked to a content node."""
    try:
        graph = _get_graph(db_path)
        bq = BiDirectionalQuery(graph)
        results = bq.taxonomy_for_content(content_id, content_table)
        return _success(results)
    except Exception as e:
        return _error(str(e))


@mcp.tool()
def full_path_context(path_str: str, db_path: str = ":memory:") -> str:
    """Return all info (Path, File/Folder, content, taxonomy) for a file-system path."""
    try:
        graph = _get_graph(db_path)
        bq = BiDirectionalQuery(graph)
        result = bq.full_path_context(path_str)
        return _success(result)
    except Exception as e:
        return _error(str(e))


@mcp.tool()
def discover_content_tables(db_path: str = ":memory:") -> str:
    """Auto-discover content node tables in Kuzu via CALL show_tables()."""
    try:
        graph = _get_graph(db_path)
        bq = BiDirectionalQuery(graph)
        tables = bq.discover_content_tables()
        return _success(tables)
    except Exception as e:
        return _error(str(e))


# ──────────────────────────────────────────────
# Context CRUD
# ──────────────────────────────────────────────


@mcp.tool()
def context_create(
    name: str,
    description: str = "",
    scope: str = "custom",
    tags: str = "",
    db_path: str = ":memory:",
) -> str:
    """Create a new context — a named grouping of related nodes."""
    try:
        graph = _get_graph(db_path)
        reg = ContextRegistry(graph)
        tag_list = [t.strip() for t in tags.split(",") if t.strip()] if tags else None
        ctx = reg.create_context(name, description=description, scope=scope, tags=tag_list)
        if ctx:
            return _success(ctx.to_dict())
        return _error(f"context '{name}' already exists")
    except Exception as e:
        return _error(str(e))


@mcp.tool()
def context_get(id_or_name: str, db_path: str = ":memory:") -> str:
    """Get a context by ID or name."""
    try:
        graph = _get_graph(db_path)
        reg = ContextRegistry(graph)
        ctx = reg.get_context(id_or_name) or reg.get_context_by_name(id_or_name)
        if ctx:
            return _success(ctx.to_dict())
        return _error(f"context '{id_or_name}' not found")
    except Exception as e:
        return _error(str(e))


@mcp.tool()
def context_list(scope: str | None = None, db_path: str = ":memory:") -> str:
    """List all contexts, optionally filtered by scope."""
    try:
        graph = _get_graph(db_path)
        reg = ContextRegistry(graph)
        if scope:
            results = reg.get_contexts_by_scope(scope)
        else:
            results = reg.list_contexts()
        return _success(results)
    except Exception as e:
        return _error(str(e))


@mcp.tool()
def context_delete(context_id: str, db_path: str = ":memory:") -> str:
    """Delete a context by ID."""
    try:
        graph = _get_graph(db_path)
        reg = ContextRegistry(graph)
        ok = reg.delete_context(context_id)
        return _success({"deleted": ok})
    except Exception as e:
        return _error(str(e))


@mcp.tool()
def context_add_participant(
    context_id: str,
    node_id: str,
    node_type: str = "File",
    role: str = "",
    db_path: str = ":memory:",
) -> str:
    """Add a participant node to a context."""
    try:
        graph = _get_graph(db_path)
        reg = ContextRegistry(graph)
        ctx = reg.get_context(context_id)
        if not ctx:
            return _error(f"context '{context_id}' not found")
        ok = ctx.add_participant(node_id, node_type, role=role)
        return _success({"added": ok})
    except Exception as e:
        return _error(str(e))


@mcp.tool()
def context_remove_participant(
    context_id: str,
    node_id: str,
    node_type: str = "File",
    db_path: str = ":memory:",
) -> str:
    """Remove a participant node from a context."""
    try:
        graph = _get_graph(db_path)
        reg = ContextRegistry(graph)
        ctx = reg.get_context(context_id)
        if not ctx:
            return _error(f"context '{context_id}' not found")
        ok = ctx.remove_participant(node_id, node_type)
        return _success({"removed": ok})
    except Exception as e:
        return _error(str(e))


@mcp.tool()
def context_participants(
    context_id: str,
    node_type: str | None = None,
    db_path: str = ":memory:",
) -> str:
    """List participants of a context, optionally filtered by node type."""
    try:
        graph = _get_graph(db_path)
        reg = ContextRegistry(graph)
        ctx = reg.get_context(context_id)
        if not ctx:
            return _error(f"context '{context_id}' not found")
        if node_type:
            results = ctx.get_participants_by_type(node_type)
        else:
            results = ctx.get_participants()
        return _success(results)
    except Exception as e:
        return _error(str(e))


# ──────────────────────────────────────────────
# Semantic Relations
# ──────────────────────────────────────────────


@mcp.tool()
def relation_add(
    rel_type: str,
    source_id: str,
    target_id: str,
    source_type: str = "File",
    target_type: str = "File",
    direction: str = "outbound",
    confidence: float = 1.0,
    description: str = "",
    db_path: str = ":memory:",
) -> str:
    """Create a semantic relation between two nodes."""
    try:
        graph = _get_graph(db_path)
        reg = SemanticRelationRegistry(graph)
        rel_id = reg.add_relation(
            rel_type, source_id, target_id,
            source_type=source_type, target_type=target_type,
            direction=direction, confidence=confidence, description=description,
        )
        if rel_id:
            return _success({"relation_id": rel_id})
        return _error("failed to create relation (nodes may not exist)")
    except Exception as e:
        return _error(str(e))


@mcp.tool()
def relation_remove(rel_type: str, source_id: str, target_id: str, db_path: str = ":memory:") -> str:
    """Remove a semantic relation between two nodes."""
    try:
        graph = _get_graph(db_path)
        reg = SemanticRelationRegistry(graph)
        ok = reg.remove_relation(rel_type, source_id, target_id)
        return _success({"removed": ok})
    except Exception as e:
        return _error(str(e))


@mcp.tool()
def relation_register_type(
    name: str,
    from_type: str = "File",
    to_type: str = "File",
    db_path: str = ":memory:",
) -> str:
    """Register a custom semantic relation type."""
    try:
        graph = _get_graph(db_path)
        reg = SemanticRelationRegistry(graph)
        table = reg.register_relation_type(name, from_type=from_type, to_type=to_type)
        return _success({"name": name, "table": table})
    except Exception as e:
        return _error(str(e))


@mcp.tool()
def relation_from_node(node_id: str, db_path: str = ":memory:") -> str:
    """List outbound semantic relations from a node."""
    try:
        graph = _get_graph(db_path)
        reg = SemanticRelationRegistry(graph)
        results = reg.get_relations_from_node(node_id)
        return _success(results)
    except Exception as e:
        return _error(str(e))


@mcp.tool()
def relation_to_node(node_id: str, db_path: str = ":memory:") -> str:
    """List inbound semantic relations to a node."""
    try:
        graph = _get_graph(db_path)
        reg = SemanticRelationRegistry(graph)
        results = reg.get_relations_to_node(node_id)
        return _success(results)
    except Exception as e:
        return _error(str(e))


@mcp.tool()
def relation_by_type(rel_type: str, db_path: str = ":memory:") -> str:
    """List all semantic relations of a given type."""
    try:
        graph = _get_graph(db_path)
        reg = SemanticRelationRegistry(graph)
        results = reg.get_relations_by_type(rel_type)
        return _success(results)
    except Exception as e:
        return _error(str(e))


@mcp.tool()
def relation_connected(node_id: str, db_path: str = ":memory:") -> str:
    """List all nodes connected (inbound or outbound) to a given node."""
    try:
        graph = _get_graph(db_path)
        reg = SemanticRelationRegistry(graph)
        nodes = reg.get_connected_nodes(node_id)
        return _success(nodes)
    except Exception as e:
        return _error(str(e))


@mcp.tool()
def relation_find_path(
    source_id: str,
    target_id: str,
    max_depth: int = 10,
    rel_type: str | None = None,
    db_path: str = ":memory:",
) -> str:
    """Find a semantic path between two nodes using BFS."""
    try:
        graph = _get_graph(db_path)
        reg = SemanticRelationRegistry(graph)
        path = reg.find_path(source_id, target_id, max_depth=max_depth, rel_type=rel_type)
        return _success({"path": path})
    except Exception as e:
        return _error(str(e))


# ──────────────────────────────────────────────
# Reports
# ──────────────────────────────────────────────


@mcp.tool()
def report_generate(report_name: str, limit: int = 10, db_path: str = ":memory:") -> str:
    """Generate a distribution report. Choices: layer-summary, extension-distribution, context-membership, depth-histogram, lifecycle-summary, layer-extension, folder-ranking, orphan-files."""
    try:
        graph = _get_graph(db_path)
        reporter = DistributionReporter(graph)
        name_map = {
            "layer-summary": "layer_summary",
            "extension-distribution": "extension_distribution",
            "context-membership": "context_membership",
            "depth-histogram": "depth_histogram",
            "lifecycle-summary": "lifecycle_state_summary",
            "layer-extension": "layer_distribution_by_extension",
            "folder-ranking": "folder_size_ranking",
            "orphan-files": "orphan_files",
        }
        method_name = name_map.get(report_name)
        if not method_name:
            return _error(f"unknown report: {report_name}")
        method = getattr(reporter, method_name)
        report = method() if method_name != "folder_size_ranking" else method(limit=limit)
        return _success({"title": report.title, "columns": report.columns, "rows": report.rows})
    except Exception as e:
        return _error(str(e))


@mcp.tool()
def report_all(db_path: str = ":memory:") -> str:
    """Run ALL 8 distribution reports at once."""
    try:
        graph = _get_graph(db_path)
        reporter = DistributionReporter(graph)
        reports = reporter.all_reports()
        result = {
            name: {"title": r.title, "columns": r.columns, "rows": r.rows}
            for name, r in reports.items()
        }
        return _success(result)
    except Exception as e:
        return _error(str(e))


# ──────────────────────────────────────────────
# Git
# ──────────────────────────────────────────────


@mcp.tool()
def git_sync(
    git_root: str | None = None,
    auto_commit: bool = False,
    message: str | None = None,
    db_path: str = ":memory:",
) -> str:
    """End-to-end git sync: gitignore -> stage untracked -> commit."""
    try:
        graph = _get_graph(db_path)
        payload: dict[str, Any] = {}
        if git_root:
            payload["git_root"] = git_root
        result = GitignoreStage(graph).execute({**payload, "git_root": git_root})
        result = GitStageUntrackedStage(graph).execute(result)
        result = GitCommitStage(auto_commit=auto_commit).execute({**result, "commit_message": message})
        return _success(result)
    except Exception as e:
        return _error(str(e))


@mcp.tool()
def git_status(git_root: str | None = None) -> str:
    """Show git status from the Stratum bridge."""
    import subprocess as _subprocess
    try:
        root = git_root
        if not root:
            r = _subprocess.run(
                ["git", "rev-parse", "--show-toplevel"],
                capture_output=True, text=True, timeout=10,
            )
            if r.returncode == 0:
                root = r.stdout.strip()
        if not root:
            return _error("not a git repository")
        result = _subprocess.run(
            ["git", "status", "--short"],
            capture_output=True, text=True, timeout=10, cwd=root,
        )
        return _success({
            "git_root": root,
            "output": result.stdout if result.stdout else "(clean)",
        })
    except Exception as e:
        return _error(str(e))


if __name__ == "__main__":
    mcp.run()
