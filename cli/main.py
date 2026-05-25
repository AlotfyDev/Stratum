"""
Stratum CLI — Presentation Layer for the Stratum File System Graph Engine.

Usage:
    stratum --help
    stratum scan path <entry-point> [options]
    stratum query combined [options]
    stratum context create <name> [options]
    ...
"""

import json
import logging
import os
import signal
import sys
import time
from typing import Any

import click
import numpy as np

from adapters.factory import AdapterFactory
from adapters.graph import KuzuGraphAdapter
from adapters.interfaces import EmbeddingAdapter, GraphDBAdapter, VectorIndexAdapter
from adapters.vector_index import FaissVectorIndexAdapter
from adapters.cache._manager import CacheManager, CacheConfig
from adapters.queries.combined import CombinedQuery
from adapters.queries.bidirectional import BiDirectionalQuery
from adapters.registries.context_registry import ContextRegistry
from adapters.registries.semantic_registry import SemanticRelationRegistry
from adapters.reports.distribution import DistributionReporter
from adapters.stages.load import DiskFileLoader, DirectoryLoader
from adapters.stages.taxonomy_load import TaxonomyLoader
from adapters.pipelines.path import PathPipeline
from adapters.pipelines.content import IngestionPipeline
from adapters.pipelines.taxonomy import TaxonomyIngestionPipeline
from adapters.stages.git_sync import GitignoreStage, GitStageUntrackedStage, GitCommitStage
from adapters.stages.watch import FileSystemWatcherDaemon, FileSystemWatcherStage, get_active_daemon
from taxonomy.core import TaxonomyGraph


logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")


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


def _get_graph(ctx) -> KuzuGraphAdapter:
    db_path = ctx.obj.get("db", ":memory:")
    return KuzuGraphAdapter(db_path)


def _get_vector_index(ctx) -> VectorIndexAdapter | None:
    vi_path = ctx.obj.get("vector_index")
    if vi_path and os.path.exists(vi_path):
        idx = FaissVectorIndexAdapter(384, "ip")
        idx.load(vi_path)
        return idx
    return None


def _get_embedder() -> EmbeddingAdapter:
    try:
        return AdapterFactory.create_embedding()
    except Exception:
        return ZeroEmbedder()


def _get_cache_manager(ctx, graph) -> CacheManager:
    cp = ctx.obj.get("checkpoint", "./cache_checkpoint")
    config = CacheConfig(checkpoint_path=cp, node_cache_seed_on_init=False)
    return CacheManager(graph=graph, config=config)


def _fmt_json(obj) -> str:
    return json.dumps(obj, indent=2, default=str, ensure_ascii=False)


def _echo_json(obj):
    click.echo(_fmt_json(obj))


def _echo_table(headers: list[str], rows: list[dict], col_map: dict[str, str] | None = None):
    if not rows:
        click.echo("(empty)")
        return
    cols = col_map or {h: h for h in headers}
    widths = {h: len(cols[h]) for h in headers}
    for row in rows:
        for h in headers:
            val = str(row.get(h, ""))
            widths[h] = max(widths[h], len(val))
    sep = "-+-".join("-" * widths[h] for h in headers)
    header_line = " | ".join(cols[h].ljust(widths[h]) for h in headers)
    click.echo(header_line)
    click.echo(sep)
    for row in rows:
        click.echo(" | ".join(str(row.get(h, "")).ljust(widths[h]) for h in headers))
    click.echo(f"({len(rows)} rows)")


def _parse_json_opt(val: str | None) -> Any:
    if val is None:
        return None
    try:
        return json.loads(val)
    except json.JSONDecodeError:
        return val


def _parse_tags(val: str | None) -> list[str] | None:
    if val is None:
        return None
    return [t.strip() for t in val.split(",") if t.strip()]


def _normalize_path(p: str) -> str:
    return p.replace("\\", "/").rstrip("/").lower()


# ═══════════════════════════════════════════════
# CLI ROOT
# ═══════════════════════════════════════════════

@click.group()
@click.version_option(version="0.1.0", prog_name="stratum")
@click.option("--db", default=":memory:", help="Kuzu database path")
@click.option("--vector-index", default=None, help="FAISS index file path")
@click.option("--checkpoint", default="./cache_checkpoint", help="Cache checkpoint directory")
@click.option("--verbose", "-v", count=True, help="Increase verbosity")
@click.pass_context
def cli(ctx, db, vector_index, checkpoint, verbose):
    """Stratum — File System Layered Graph Engine."""
    ctx.ensure_object(dict)
    ctx.obj["db"] = db
    ctx.obj["vector_index"] = vector_index
    ctx.obj["checkpoint"] = checkpoint
    ctx.obj["verbose"] = verbose
    if verbose:
        logging.getLogger().setLevel(logging.DEBUG if verbose > 1 else logging.INFO)


# ──────────────────────────────────────────────
# 1. SCAN / INGEST
# ──────────────────────────────────────────────

@cli.group()
def scan():
    """Scan filesystem and create graph nodes."""


@scan.command()
@click.argument("entry_point", type=click.Path(exists=True))
@click.option("--patterns", default="", help="File extension patterns (.py,.md,.json)")
@click.option("--mode", type=click.Choice(["recreate", "incremental"]), default="incremental")
@click.option("--dimension", default=384, type=int, help="Embedding dimension")
@click.option("--no-embed", is_flag=True, help="Skip embedding generation")
@click.option("--cache", is_flag=True, help="Enable cache filtering")
@click.option("--recovery", default=None, help="Recovery config JSON")
@click.option("--metric", type=click.Choice(["ip", "l2"]), default="ip")
@click.pass_context
def path(ctx, entry_point, patterns, mode, dimension, no_embed, cache, recovery, metric):
    """Scan a directory tree, create Path/Folder/File/Layer nodes in Kuzu."""
    graph = _get_graph(ctx)
    cm = _get_cache_manager(ctx, graph) if cache else None
    embedder = None if no_embed else _get_embedder()
    vi = _get_vector_index(ctx)
    pattern_set = set(p.strip() for p in patterns.split(",")) if patterns else None
    recovery_cfg = _parse_json_opt(recovery) if recovery else None

    pipeline = PathPipeline(
        graph=graph,
        embedder=embedder,
        file_patterns=pattern_set,
        cache_manager=cm,
        vector_index=vi,
        dimension=dimension,
    )
    try:
        result = pipeline.run({"entry_point_path": entry_point, "mode": mode})
        _echo_json(result)
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@cli.group()
def ingest():
    """Ingest content or taxonomy into the graph."""


@ingest.command()
@click.argument("source", type=click.Path(exists=True), required=False)
@click.option("--items", default=None, help="JSON items array (bypasses loader)")
@click.option("--mode", type=click.Choice(["recreate", "incremental"]), default="incremental")
@click.option("--extensions", default=None, help="Parser extensions mapping JSON")
@click.option("--dimension", default=384, type=int, help="Embedding dimension")
@click.option("--cache", is_flag=True, help="Enable cache filtering")
@click.option("--loader", type=click.Choice(["disk", "directory"]), default="disk")
@click.option("--file-pattern", default="*", help="Glob pattern for loader")
@click.option("--no-router", is_flag=True, help="Skip parser routing")
@click.option("--recovery", default=None, help="Recovery config JSON")
@click.option("--metric", type=click.Choice(["ip", "l2"]), default="ip")
@click.pass_context
def content(ctx, source, items, mode, extensions, dimension, cache, loader, file_pattern, no_router, recovery, metric):
    """Ingest content files — load, parse, enrich, embed, store."""
    graph = _get_graph(ctx)
    embedder = _get_embedder()
    vi = _get_vector_index(ctx) or FaissVectorIndexAdapter(dimension, metric)
    cm = _get_cache_manager(ctx, graph) if cache else None
    ext_map = _parse_json_opt(extensions) if extensions else None

    loader_inst = DiskFileLoader(file_pattern=file_pattern) if loader == "disk" else DirectoryLoader(file_pattern=file_pattern)

    pipeline = IngestionPipeline(
        embedder=embedder,
        graph=graph,
        vector_index=vi,
        loader=loader_inst,
        mode=mode,
        cache_manager=cm,
    )
    try:
        if source:
            result = pipeline.run(source=source)
        elif items:
            result = pipeline.run(items=_parse_json_opt(items))
        else:
            click.echo("Error: provide --source or --items", err=True)
            sys.exit(1)
        _echo_json(result)
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@ingest.command()
@click.option("--source", type=click.Path(exists=True), help="Taxonomy source file")
@click.option("--mode", type=click.Choice(["recreate", "incremental"]), default="recreate")
@click.option("--dimension", default=384, type=int, help="Embedding dimension")
@click.option("--cache", is_flag=True, help="Enable cache filtering")
@click.option("--recovery", default=None, help="Recovery config JSON")
@click.option("--metric", type=click.Choice(["ip", "l2"]), default="ip")
@click.pass_context
def taxonomy(ctx, source, mode, dimension, cache, recovery, metric):
    """Ingest taxonomy graph — TaxonomyNode + enum + edge tables."""
    graph = _get_graph(ctx)
    embedder = _get_embedder()
    vi = _get_vector_index(ctx) or FaissVectorIndexAdapter(dimension, metric)
    cm = _get_cache_manager(ctx, graph) if cache else None

    pipeline = TaxonomyIngestionPipeline(
        embedder=embedder,
        graph=graph,
        vector_index=vi,
        loader=TaxonomyLoader() if source else None,
        dimension=dimension,
        mode=mode,
        cache_manager=cm,
    )
    try:
        tax_graph = TaxonomyGraph()
        if source:
            tax_graph.load(source)
        result = pipeline.run(source=tax_graph if source else None)
        _echo_json(result)
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


# ──────────────────────────────────────────────
# 2. QUERY
# ──────────────────────────────────────────────

@cli.group()
def query():
    """Query the graph — hybrid Cypher + semantic, bridge queries."""


@query.command()
@click.option("--cypher", default=None, help="Cypher structural query")
@click.option("--semantic", default=None, help="Natural language semantic query")
@click.option("--mode", type=click.Choice(["intersect", "union", "rank"]), default="intersect")
@click.option("--limit", default=20, type=int, help="Max results")
@click.option("--params", default=None, help="Cypher query params JSON")
@click.pass_context
def combined(ctx, cypher, semantic, mode, limit, params):
    """Hybrid Cypher + semantic search with merge modes."""
    graph = _get_graph(ctx)
    vi = _get_vector_index(ctx)
    embedder = _get_embedder()

    if not vi:
        click.echo("Error: no vector index available (use --vector-index)", err=True)
        sys.exit(1)

    cq = CombinedQuery(graph, vi, embedder)
    try:
        results = cq.query(cypher=cypher, semantic=semantic, merge_mode=mode, limit=limit, cypher_params=_parse_json_opt(params))
        _echo_table(
            ["node_id", "node_type", "name", "path", "semantic_score", "cypher_match", "semantic_match"],
            [r.__dict__ for r in results],
        )
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@query.command()
@click.argument("text")
@click.option("--k", default=5, type=int, help="Number of neighbors")
@click.option("--table", default="Document", help="Target node table")
@click.pass_context
def semantic(ctx, text, k, table):
    """Embed a natural-language query, search vector index."""
    vi = _get_vector_index(ctx)
    embedder = _get_embedder()

    if not vi:
        click.echo("Error: no vector index available", err=True)
        sys.exit(1)

    try:
        vector = embedder.embed_query(text)
        indices, distances = vi.search(np.array([vector]), k)
        click.echo(f"Results for: {text}")
        for idx, dist in zip(indices, distances):
            click.echo(f"  [{idx}] distance={dist:.4f}")
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@query.group()
def bridge():
    """Bi-directional taxonomy<->content bridge queries."""


@bridge.command()
@click.argument("taxonomy_node_id")
@click.pass_context
def content_for_taxonomy(ctx, taxonomy_node_id):
    """Find content nodes linked to a taxonomy node."""
    graph = _get_graph(ctx)
    bq = BiDirectionalQuery(graph)
    try:
        results = bq.content_for_taxonomy(taxonomy_node_id)
        _echo_json(results)
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@bridge.command()
@click.argument("content_id", type=int)
@click.argument("content_table")
@click.pass_context
def taxonomy_for_content(ctx, content_id, content_table):
    """Find taxonomy nodes linked to a content node."""
    graph = _get_graph(ctx)
    bq = BiDirectionalQuery(graph)
    try:
        results = bq.taxonomy_for_content(content_id, content_table)
        _echo_json(results)
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@bridge.command()
@click.argument("path_str")
@click.pass_context
def full_path_context(ctx, path_str):
    """Return Path, File/Folder, content, taxonomy for a path."""
    graph = _get_graph(ctx)
    bq = BiDirectionalQuery(graph)
    try:
        result = bq.full_path_context(path_str)
        _echo_json(result)
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@bridge.command(name="discover-tables")
@click.pass_context
def discover_tables(ctx):
    """Auto-discover content node tables in Kuzu."""
    graph = _get_graph(ctx)
    bq = BiDirectionalQuery(graph)
    try:
        tables = bq.discover_content_tables()
        click.echo("\n".join(tables) if tables else "(none)")
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@query.command()
@click.option("--cypher", required=True, help="Cypher query")
@click.option("--semantic", required=True, help="Semantic query")
@click.option("--limit", default=20, type=int)
@click.pass_context
def intersect(ctx, cypher, semantic, limit):
    """Combined query — intersect mode (must match both)."""
    ctx.invoke(combined, cypher=cypher, semantic=semantic, mode="intersect", limit=limit, params=None)


@query.command()
@click.option("--cypher", required=True, help="Cypher query")
@click.option("--semantic", required=True, help="Semantic query")
@click.option("--limit", default=20, type=int)
@click.pass_context
def union(ctx, cypher, semantic, limit):
    """Combined query — union mode (match either)."""
    ctx.invoke(combined, cypher=cypher, semantic=semantic, mode="union", limit=limit, params=None)


@query.command()
@click.option("--cypher", required=True, help="Cypher query")
@click.option("--semantic", required=True, help="Semantic query")
@click.option("--limit", default=20, type=int)
@click.pass_context
def rank(ctx, cypher, semantic, limit):
    """Combined query — rank mode (Cypher candidates, semantic ranking)."""
    ctx.invoke(combined, cypher=cypher, semantic=semantic, mode="rank", limit=limit, params=None)


# ──────────────────────────────────────────────
# 3. CONTEXT
# ──────────────────────────────────────────────

@cli.group()
def context():
    """Manage contexts — named groupings of related nodes."""


@context.command()
@click.argument("name")
@click.option("--description", default="", help="Context description")
@click.option("--scope", type=click.Choice(["file", "folder", "layer", "cross_layer", "domain", "custom"]), default="custom")
@click.option("--tags", default=None, help="Comma-separated tags")
@click.option("--metadata", default=None, help="Metadata JSON")
@click.pass_context
def create(ctx, name, description, scope, tags, metadata):
    """Create a new context."""
    graph = _get_graph(ctx)
    reg = ContextRegistry(graph)
    try:
        ctx_obj = reg.create_context(name, description=description, scope=scope, tags=_parse_tags(tags), metadata=_parse_json_opt(metadata))
        if ctx_obj:
            _echo_json(ctx_obj.to_dict())
        else:
            click.echo(f"Error: context '{name}' already exists", err=True)
            sys.exit(1)
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@context.command()
@click.argument("id_or_name")
@click.pass_context
def get(ctx, id_or_name):
    """Get a context by ID or name."""
    graph = _get_graph(ctx)
    reg = ContextRegistry(graph)
    try:
        ctx_obj = reg.get_context(id_or_name) or reg.get_context_by_name(id_or_name)
        if ctx_obj:
            _echo_json(ctx_obj.to_dict())
        else:
            click.echo(f"Context '{id_or_name}' not found", err=True)
            sys.exit(1)
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@context.command(name="list")
@click.option("--scope", default=None, help="Filter by scope")
@click.pass_context
def list_contexts(ctx, scope):
    """List all contexts."""
    graph = _get_graph(ctx)
    reg = ContextRegistry(graph)
    try:
        results = reg.get_contexts_by_scope(scope) if scope else reg.list_contexts()
        _echo_table(["name", "id", "scope", "description", "lifecycle_state"], results)
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@context.command()
@click.argument("context_id")
@click.option("--description", default=None, help="New description")
@click.option("--tags", default=None, help="Comma-separated tags")
@click.option("--metadata", default=None, help="Metadata JSON")
@click.option("--scope", default=None, help="New scope")
@click.option("--name", default=None, help="New name")
@click.option("--state", default=None, help="Lifecycle state")
@click.pass_context
def update(ctx, context_id, **kwargs):
    """Update context properties."""
    graph = _get_graph(ctx)
    reg = ContextRegistry(graph)
    clean = {}
    if kwargs.get("description") is not None:
        clean["description"] = kwargs["description"]
    if kwargs.get("tags") is not None:
        clean["tags"] = _parse_tags(kwargs["tags"])
    if kwargs.get("metadata") is not None:
        clean["metadata"] = _parse_json_opt(kwargs["metadata"])
    if kwargs.get("scope") is not None:
        clean["scope"] = kwargs["scope"]
    if kwargs.get("name") is not None:
        clean["name"] = kwargs["name"]
    if kwargs.get("state") is not None:
        clean["lifecycle_state"] = kwargs["state"]

    if not clean:
        click.echo("No properties to update", err=True)
        sys.exit(1)

    try:
        ok = reg.update_context(context_id, **clean)
        click.echo("updated" if ok else "not found")
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@context.command()
@click.argument("context_id")
@click.pass_context
def delete(ctx, context_id):
    """Delete a context."""
    graph = _get_graph(ctx)
    reg = ContextRegistry(graph)
    try:
        ok = reg.delete_context(context_id)
        click.echo("deleted" if ok else "not found")
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@context.command()
@click.argument("context_id")
@click.argument("node_id")
@click.option("--type", "node_type", type=click.Choice(["File", "Folder", "Layer", "Path", "TaxonomyNode"]), default="File")
@click.option("--role", default="", help="Role string")
@click.pass_context
def add_participant(ctx, context_id, node_id, node_type, role):
    """Add a participant node to a context."""
    graph = _get_graph(ctx)
    reg = ContextRegistry(graph)
    try:
        ctx_obj = reg.get_context(context_id)
        if not ctx_obj:
            click.echo(f"Context '{context_id}' not found", err=True)
            sys.exit(1)
        ok = ctx_obj.add_participant(node_id, node_type, role=role)
        click.echo("added" if ok else "failed")
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@context.command()
@click.argument("context_id")
@click.argument("node_id")
@click.option("--type", "node_type", default="File")
@click.pass_context
def remove_participant(ctx, context_id, node_id, node_type):
    """Remove a participant from a context."""
    graph = _get_graph(ctx)
    reg = ContextRegistry(graph)
    try:
        ctx_obj = reg.get_context(context_id)
        if not ctx_obj:
            click.echo(f"Context '{context_id}' not found", err=True)
            sys.exit(1)
        ok = ctx_obj.remove_participant(node_id, node_type)
        click.echo("removed" if ok else "not found")
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@context.command()
@click.argument("context_id")
@click.option("--type", "node_type", default=None, help="Filter by type")
@click.pass_context
def participants(ctx, context_id, node_type):
    """List participants of a context."""
    graph = _get_graph(ctx)
    reg = ContextRegistry(graph)
    try:
        ctx_obj = reg.get_context(context_id)
        if not ctx_obj:
            click.echo(f"Context '{context_id}' not found", err=True)
            sys.exit(1)
        if node_type:
            results = ctx_obj.get_participants_by_type(node_type)
        else:
            results = ctx_obj.get_participants()
        _echo_table(["node_id", "node_type", "role", "added_at"], results)
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@context.command()
@click.argument("context_id")
@click.argument("relation_id")
@click.pass_context
def add_relation(ctx, context_id, relation_id):
    """Associate a relation ID with a context."""
    graph = _get_graph(ctx)
    reg = ContextRegistry(graph)
    try:
        ctx_obj = reg.get_context(context_id)
        if not ctx_obj:
            click.echo(f"Context '{context_id}' not found", err=True)
            sys.exit(1)
        ok = ctx_obj.add_relation(relation_id)
        click.echo("added" if ok else "already present")
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@context.command()
@click.argument("context_id")
@click.argument("relation_id")
@click.pass_context
def remove_relation(ctx, context_id, relation_id):
    """Remove a relation from a context."""
    graph = _get_graph(ctx)
    reg = ContextRegistry(graph)
    sem_reg = SemanticRelationRegistry(graph)
    try:
        ctx_obj = reg.get_context(context_id)
        if not ctx_obj:
            click.echo(f"Context '{context_id}' not found", err=True)
            sys.exit(1)
        ok = ctx_obj.remove_relation(sem_reg, relation_id)
        click.echo("removed" if ok else "not found")
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@context.command(name="create-relation")
@click.argument("context_id")
@click.argument("rel_type")
@click.argument("source_id")
@click.argument("target_id")
@click.option("--source-type", default="File")
@click.option("--target-type", default="File")
@click.option("--confidence", default=1.0, type=float)
@click.option("--description", default="")
@click.option("--tags", default=None)
@click.option("--metadata", default=None)
@click.option("--source", default="auto")
@click.option("--direction", default="outbound")
@click.pass_context
def create_relation(ctx, context_id, rel_type, source_id, target_id, **kwargs):
    """Create a relation and associate with a context."""
    graph = _get_graph(ctx)
    reg = ContextRegistry(graph)
    sem_reg = SemanticRelationRegistry(graph)
    try:
        ctx_obj = reg.get_context(context_id)
        if not ctx_obj:
            click.echo(f"Context '{context_id}' not found", err=True)
            sys.exit(1)
        rel_id = ctx_obj.add_relation_from_registry(
            sem_reg, rel_type, source_id, target_id,
            source_type=kwargs.get("source_type", "File"),
            target_type=kwargs.get("target_type", "File"),
            direction=kwargs.get("direction", "outbound"),
            confidence=kwargs.get("confidence", 1.0),
            description=kwargs.get("description", ""),
            tags=_parse_tags(kwargs.get("tags")),
            metadata=_parse_json_opt(kwargs.get("metadata")),
            source=kwargs.get("source", "auto"),
        )
        if rel_id:
            click.echo(rel_id)
        else:
            click.echo("failed", err=True)
            sys.exit(1)
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


# ──────────────────────────────────────────────
# 4. RELATIONS
# ──────────────────────────────────────────────

@cli.group()
def relation():
    """Manage semantic relations between nodes."""


@relation.command()
@click.argument("rel_type")
@click.argument("source_id")
@click.argument("target_id")
@click.option("--source-type", default="File")
@click.option("--target-type", default="File")
@click.option("--direction", type=click.Choice(["outbound", "inbound"]), default="outbound")
@click.option("--confidence", default=1.0, type=float)
@click.option("--description", default="")
@click.option("--tags", default=None)
@click.option("--metadata", default=None)
@click.option("--source", default="auto")
@click.option("--context", default=None, help="Context ID to scope relation")
@click.pass_context
def add(ctx, rel_type, source_id, target_id, **kwargs):
    """Create a semantic relation between two nodes."""
    graph = _get_graph(ctx)
    sem_reg = SemanticRelationRegistry(graph)
    try:
        rel_id = sem_reg.add_relation(
            rel_type, source_id, target_id,
            source_type=kwargs.get("source_type", "File"),
            target_type=kwargs.get("target_type", "File"),
            direction=kwargs.get("direction", "outbound"),
            confidence=kwargs.get("confidence", 1.0),
            description=kwargs.get("description", ""),
            tags=_parse_tags(kwargs.get("tags")),
            metadata=_parse_json_opt(kwargs.get("metadata")),
            source=kwargs.get("source", "auto"),
            context_id=kwargs.get("context", ""),
        )
        if rel_id:
            click.echo(rel_id)
        else:
            click.echo("failed (nodes may not exist)", err=True)
            sys.exit(1)
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@relation.command()
@click.argument("rel_type")
@click.argument("source_id")
@click.argument("target_id")
@click.pass_context
def remove(ctx, rel_type, source_id, target_id):
    """Remove a semantic relation."""
    graph = _get_graph(ctx)
    sem_reg = SemanticRelationRegistry(graph)
    try:
        ok = sem_reg.remove_relation(rel_type, source_id, target_id)
        click.echo("removed" if ok else "not found")
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@relation.command(name="register-type")
@click.argument("name")
@click.option("--from", "from_type", default="File")
@click.option("--to", "to_type", default="File")
@click.pass_context
def register_type(ctx, name, from_type, to_type):
    """Register a custom relation type."""
    graph = _get_graph(ctx)
    sem_reg = SemanticRelationRegistry(graph)
    try:
        table = sem_reg.register_relation_type(name, from_type=from_type, to_type=to_type)
        click.echo(f"Registered: {name} -> {table}")
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@relation.command(name="from-node")
@click.argument("node_id")
@click.pass_context
def from_node(ctx, node_id):
    """List outbound relations from a node."""
    graph = _get_graph(ctx)
    sem_reg = SemanticRelationRegistry(graph)
    try:
        results = sem_reg.get_relations_from_node(node_id)
        _echo_json(results)
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@relation.command(name="to-node")
@click.argument("node_id")
@click.pass_context
def to_node(ctx, node_id):
    """List inbound relations to a node."""
    graph = _get_graph(ctx)
    sem_reg = SemanticRelationRegistry(graph)
    try:
        results = sem_reg.get_relations_to_node(node_id)
        _echo_json(results)
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@relation.command(name="by-type")
@click.argument("rel_type")
@click.pass_context
def by_type(ctx, rel_type):
    """List all relations of a given type."""
    graph = _get_graph(ctx)
    sem_reg = SemanticRelationRegistry(graph)
    try:
        results = sem_reg.get_relations_by_type(rel_type)
        _echo_json(results)
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@relation.command()
@click.argument("node_id")
@click.pass_context
def connected(ctx, node_id):
    """List all nodes connected to a node."""
    graph = _get_graph(ctx)
    sem_reg = SemanticRelationRegistry(graph)
    try:
        nodes = sem_reg.get_connected_nodes(node_id)
        click.echo("\n".join(nodes) if nodes else "(none)")
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@relation.command(name="find-path")
@click.argument("source_id")
@click.argument("target_id")
@click.option("--max-depth", default=10, type=int)
@click.option("--type", "rel_type_filter", default=None)
@click.pass_context
def find_path(ctx, source_id, target_id, max_depth, rel_type_filter):
    """Find a semantic path between two nodes."""
    graph = _get_graph(ctx)
    sem_reg = SemanticRelationRegistry(graph)
    try:
        path = sem_reg.find_path(source_id, target_id, max_depth=max_depth, rel_type=rel_type_filter)
        if path:
            click.echo(" -> ".join(path))
        else:
            click.echo("no path found")
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@relation.command()
@click.argument("context_id")
@click.pass_context
def subgraph(ctx, context_id):
    """Get relations scoped to a context."""
    graph = _get_graph(ctx)
    sem_reg = SemanticRelationRegistry(graph)
    reg = ContextRegistry(graph)
    try:
        ctx_obj = reg.get_context(context_id)
        if not ctx_obj:
            click.echo(f"Context '{context_id}' not found", err=True)
            sys.exit(1)
        results = sem_reg.get_subgraph(ctx_obj)
        _echo_json(results)
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@relation.command()
@click.argument("rel_type")
@click.argument("source_id")
@click.argument("target_id")
@click.pass_context
def reverse(ctx, rel_type, source_id, target_id):
    """Reverse a relation (swap source/target, flip direction)."""
    graph = _get_graph(ctx)
    sem_reg = SemanticRelationRegistry(graph)
    try:
        rels = sem_reg.get_relations_by_type(rel_type)
        for r in rels:
            if r["source_id"] == source_id and r["target_id"] == target_id:
                reversed_ = sem_reg.reverse(r)
                _echo_json(reversed_)
                return
        click.echo("relation not found", err=True)
        sys.exit(1)
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


# ──────────────────────────────────────────────
# 5. GIT SYNC
# ──────────────────────────────────────────────

@cli.group()
def git():
    """Git-Stratum bidirectional sync operations."""


@git.command()
@click.option("--git-root", default=None, help="Git repo root (auto-detect)")
@click.option("--auto-commit", is_flag=True, help="Auto-commit staged files")
@click.option("--message", default=None, help="Commit message")
@click.pass_context
def sync(ctx, git_root, auto_commit, message):
    """End-to-end git sync: gitignore -> stage untracked -> commit."""
    graph = _get_graph(ctx)
    payload = {}
    if git_root:
        payload["git_root"] = git_root
    try:
        result = GitignoreStage(graph).execute({**payload, "git_root": git_root})
        result = GitStageUntrackedStage(graph).execute(result)
        result = GitCommitStage(auto_commit=auto_commit).execute({**result, "commit_message": message})
        _echo_json(result)
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@git.command()
@click.option("--git-root", default=None, help="Git repo root (auto-detect)")
@click.pass_context
def gitignore(ctx, git_root):
    """Parse .gitignore and mark is_gitignored on File/Folder nodes."""
    graph = _get_graph(ctx)
    try:
        result = GitignoreStage(graph).execute({"git_root": git_root})
        click.echo(f"Ignored: {result.get('gitignore_count', 0)} files, {result.get('gitignore_patterns', 0)} patterns")
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@git.command(name="stage-untracked")
@click.option("--git-root", default=None, help="Git repo root (auto-detect)")
@click.pass_context
def stage_untracked(ctx, git_root):
    """Find Stratum-tracked files not tracked by git and git add."""
    graph = _get_graph(ctx)
    try:
        result = GitStageUntrackedStage(graph).execute({"git_root": git_root})
        staged = result.get("staged_files", [])
        click.echo(f"Staged {result.get('staged_count', 0)} file(s): {', '.join(staged) if staged else '(none)'}")
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@git.command()
@click.option("--auto-commit", is_flag=True)
@click.option("--message", default=None)
@click.option("--git-root", default=None)
@click.pass_context
def commit(ctx, auto_commit, message, git_root):
    """Commit staged changes (or display readiness)."""
    try:
        result = GitCommitStage(auto_commit=auto_commit).execute({"git_root": git_root, "commit_message": message})
        if result.get("commit_ready"):
            click.echo(f"Ready to commit: {len(result.get('commit_staged_files', []))} file(s)")
            click.echo(f"Suggestion: {result.get('commit_suggestion', '')}")
            if result.get("commit_hash"):
                click.echo(f"Committed: {result['commit_hash']}")
        else:
            click.echo("Nothing to commit")
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@git.command()
@click.option("--git-root", default=None)
@click.pass_context
def status(ctx, git_root):
    """Show Stratum-git bridge status."""
    import subprocess
    root = git_root
    if not root:
        try:
            r = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, timeout=10)
            if r.returncode == 0:
                root = r.stdout.strip()
        except Exception:
            pass
    if not root:
        click.echo("Not a git repository")
        return
    result = subprocess.run(["git", "status", "--short"], capture_output=True, text=True, timeout=10, cwd=root)
    click.echo(f"Git root: {root}")
    click.echo(result.stdout if result.stdout else "(clean)")


@git.command()
@click.option("--git-root", default=None)
@click.option("--mode", type=click.Choice(["auto", "off", "commit_gate", "diff", "full"]), default="auto")
@click.pass_context
def gate(ctx, git_root, mode):
    """Check git commit gate — skip pipeline if HEAD unchanged."""
    from adapters.cache._stages.git_gate import GitCommitGate
    import subprocess
    root = git_root
    if not root:
        try:
            r = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, timeout=10)
            if r.returncode == 0:
                root = r.stdout.strip()
        except Exception:
            pass
    if not root:
        click.echo("Not a git repository", err=True)
        sys.exit(1)
    graph = _get_graph(ctx)
    cm = _get_cache_manager(ctx, graph)
    try:
        result = GitCommitGate(cm, root).execute({"git_root": root, "gate_mode": mode})
        click.echo(f"Gate mode={mode}, skip={result.get('git_skip_pipeline', False)}")
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@git.command()
@click.argument("base", required=False)
@click.argument("target", required=False)
@click.option("--git-root", default=None)
@click.option("--similarity", default=50, type=int)
@click.option("--include-untracked", is_flag=True)
@click.pass_context
def diff(ctx, base, target, git_root, similarity, include_untracked):
    """Compute git diff with rename detection."""
    from adapters.cache._stages.git_diff import GitDiffStage
    graph = _get_graph(ctx)
    cm = _get_cache_manager(ctx, graph)
    try:
        payload = {"git_root": git_root, "similarity": similarity, "include_untracked": include_untracked}
        if base:
            payload["base"] = base
        if target:
            payload["target"] = target
        result = GitDiffStage(cm).execute(payload)
        _echo_json(result)
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


# ──────────────────────────────────────────────
# 6. REPORTS
# ──────────────────────────────────────────────

@cli.group()
def report():
    """Generate distribution/aggregation reports."""


@report.command(name="generate")
@click.argument("report_name", type=click.Choice([
    "layer-summary", "extension-distribution", "context-membership",
    "depth-histogram", "lifecycle-summary", "layer-extension",
    "folder-ranking", "orphan-files"
]))
@click.option("--limit", default=10, type=int)
@click.option("--format", "output_format", type=click.Choice(["text", "json", "csv"]), default="text")
@click.pass_context
def generate(ctx, report_name, limit, output_format):
    """Generate a distribution report."""
    graph = _get_graph(ctx)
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
    try:
        method_name = name_map[report_name]
        method = getattr(reporter, method_name)
        report_obj = method() if method_name != "folder_size_ranking" else method(limit=limit)
        if output_format == "json":
            _echo_json(report_obj.rows)
        elif output_format == "csv":
            if report_obj.rows and report_obj.columns:
                click.echo(",".join(report_obj.columns))
                for row in report_obj.rows:
                    click.echo(",".join(str(row.get(c, "")) for c in report_obj.columns))
        else:
            click.echo(report_obj.to_text())
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@report.command(name="all")
@click.option("--format", "output_format", type=click.Choice(["text", "json", "csv"]), default="text")
@click.pass_context
def all_reports(ctx, output_format):
    """Run ALL 8 distribution reports at once."""
    graph = _get_graph(ctx)
    reporter = DistributionReporter(graph)
    try:
        reports = reporter.all_reports()
        if output_format == "json":
            _echo_json({name: r.rows for name, r in reports.items()})
        else:
            for name, r in reports.items():
                click.echo(r.to_text())
                click.echo("")
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


# ──────────────────────────────────────────────
# 7. CACHE
# ──────────────────────────────────────────────

@cli.group()
def cache():
    """Manage cache stores."""


@cache.command()
@click.pass_context
def status(ctx):
    """Show cache manager statistics."""
    graph = _get_graph(ctx)
    cm = _get_cache_manager(ctx, graph)
    try:
        _echo_json(cm.stats())
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@cache.command()
@click.argument("category", type=click.Choice(["nodes", "hashes", "queries"]))
@click.argument("key")
@click.pass_context
def invalidate(ctx, category, key):
    """Invalidate a cache entry."""
    graph = _get_graph(ctx)
    cm = _get_cache_manager(ctx, graph)
    try:
        cm.invalidate(category, key)
        click.echo("invalidated")
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@cache.command()
@click.argument("categories", nargs=-1, type=click.Choice(["nodes", "hashes", "embeddings", "metadata", "queries", "run_state"]))
@click.pass_context
def clear(ctx, categories):
    """Clear cache stores."""
    graph = _get_graph(ctx)
    cm = _get_cache_manager(ctx, graph)
    try:
        cm.clear(list(categories) if categories else None)
        click.echo("cleared")
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@cache.group()
def checkpoint():
    """Save/load cache checkpoints."""


@checkpoint.command(name="save")
@click.option("--path", default=None, help="Checkpoint directory")
@click.pass_context
def checkpoint_save(ctx, path):
    """Save cache checkpoint to disk."""
    graph = _get_graph(ctx)
    cm = _get_cache_manager(ctx, graph)
    try:
        cm.save_checkpoint(path)
        click.echo(f"Checkpoint saved to {path or cm.config.checkpoint_path}")
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@checkpoint.command(name="load")
@click.option("--path", default=None, help="Checkpoint directory")
@click.pass_context
def checkpoint_load(ctx, path):
    """Load cache checkpoint from disk."""
    graph = _get_graph(ctx)
    cm = _get_cache_manager(ctx, graph)
    try:
        cm.load_checkpoint(path)
        click.echo(f"Checkpoint loaded from {path or cm.config.checkpoint_path}")
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@cache.command()
@click.argument("categories", nargs=-1)
@click.pass_context
def refresh(ctx, categories):
    """Refresh cache from Kuzu graph."""
    graph = _get_graph(ctx)
    cm = _get_cache_manager(ctx, graph)
    try:
        cm.refresh(list(categories) if categories else None)
        click.echo("refreshed")
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@cache.command(name="flush-renames")
@click.pass_context
def flush_renames(ctx):
    """Flush cached rename changes to Kuzu."""
    graph = _get_graph(ctx)
    cm = _get_cache_manager(ctx, graph)
    try:
        count = cm.flush_renames()
        click.echo(f"Flushed {count} renamed entries")
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@cache.command(name="set-model")
@click.argument("model_name")
@click.pass_context
def set_model(ctx, model_name):
    """Change embedding model."""
    graph = _get_graph(ctx)
    cm = _get_cache_manager(ctx, graph)
    try:
        cm.set_model(model_name)
        click.echo(f"Model set to {model_name}")
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@cache.command()
@click.argument("paths", nargs=-1, required=True)
@click.pass_context
def classify(ctx, paths):
    """Classify paths against cache (new/active/deleted)."""
    graph = _get_graph(ctx)
    cm = _get_cache_manager(ctx, graph)
    try:
        stored = cm.nodes.get_all_paths()
        for p in paths:
            norm = _normalize_path(p)
            if norm in stored:
                entry = cm.nodes.get_node_by_path(p)
                state = entry.lifecycle_state if entry else "active"
                click.echo(f"{p}: active ({state})")
            else:
                click.echo(f"{p}: new")
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


# ──────────────────────────────────────────────
# 8. STATUS / INFO
# ──────────────────────────────────────────────

@cli.command()
@click.pass_context
def status(ctx):
    """Show overall system status — graph, vector index, embedding, cache."""
    import kuzu
    info = {
        "db": ctx.obj.get("db", ":memory:"),
        "vector_index": ctx.obj.get("vector_index"),
        "checkpoint": ctx.obj.get("checkpoint", "./cache_checkpoint"),
        "verbose": ctx.obj.get("verbose", 0),
    }
    try:
        graph = _get_graph(ctx)
        tables = graph.execute("CALL show_tables() RETURN *")
        info["graph_connected"] = True
        info["table_count"] = len(tables) if tables else 0
    except Exception:
        info["graph_connected"] = False

    try:
        vi = _get_vector_index(ctx)
        info["vector_index_size"] = vi.size if vi else 0
    except Exception:
        info["vector_index_size"] = 0

    try:
        embedder = _get_embedder()
        info["embedder"] = embedder.model_name
        info["embedding_dimension"] = embedder.dimension
    except Exception:
        info["embedder"] = "unavailable"

    cm = _get_cache_manager(ctx, graph)
    try:
        info["cache_stats"] = cm.stats()
    except Exception:
        info["cache_stats"] = {}

    _echo_json(info)


@cli.command()
@click.argument("query_str")
@click.option("--params", default=None, help="Query params JSON")
@click.pass_context
def cypher(ctx, query_str, params):
    """Execute arbitrary Cypher query."""
    graph = _get_graph(ctx)
    try:
        rows = graph.execute(query_str, _parse_json_opt(params) or {})
        _echo_json(rows if rows else [])
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@cli.group(name="config")
def config_group():
    """View configuration."""


@config_group.command(name="show")
@click.pass_context
def config_show(ctx):
    """Show current configuration."""
    _echo_json(ctx.obj)


# ──────────────────────────────────────────────
# 9. FACTORY / INIT
# ──────────────────────────────────────────────

@cli.command()
@click.option("--db", default="./stratum.db", help="Kuzu database path")
@click.option("--create-db/--no-create-db", default=True)
@click.option("--vector-dimension", default=384, type=int)
@click.option("--vector-metric", type=click.Choice(["ip", "l2"]), default="ip")
@click.option("--model-dir", default=None, help="Embedding model directory")
@click.option("--model-name", default="multilingual-e5-small")
@click.option("--provider", default="onnx")
@click.option("--checkpoint", default="./cache_checkpoint")
@click.option("--cache-max-mb", default=512, type=int)
@click.option("--query-cache-size", default=1000, type=int)
@click.option("--query-ttl", default=300, type=int)
@click.pass_context
def init(ctx, db, create_db, vector_dimension, vector_metric, model_dir, model_name,
         provider, checkpoint, cache_max_mb, query_cache_size, query_ttl):
    """Initialize a Stratum project."""
    if not create_db:
        click.echo("--no-create-db: skipping initialization")
        return

    os.makedirs(os.path.dirname(db) if os.path.dirname(db) else ".", exist_ok=True)
    graph = KuzuGraphAdapter(db)

    path_schema = {
        "id": "STRING", "path_str": "STRING", "path_hash": "STRING",
        "absolute_path": "STRING", "relative_path": "STRING",
        "depth": "INT64", "lifecycle_state": "STRING DEFAULT 'active'",
    }
    folder_schema = {
        "id": "STRING", "name": "STRING", "path_hash": "STRING",
        "is_entry_point": "BOOL DEFAULT false", "lifecycle_state": "STRING DEFAULT 'active'",
        "is_gitignored": "BOOL DEFAULT false",
        "embedding": f"FLOAT[{vector_dimension}]",
    }
    file_schema = {
        "id": "STRING", "name": "STRING", "path_hash": "STRING",
        "extension": "STRING", "file_size": "INT64", "lifecycle_state": "STRING DEFAULT 'active'",
        "is_gitignored": "BOOL DEFAULT false", "modified_time": "INT64 DEFAULT 0",
        "embedding": f"FLOAT[{vector_dimension}]",
    }
    layer_schema = {
        "id": "STRING", "name": "STRING", "level": "INT64",
        "path_hash": "STRING DEFAULT ''", "label": "STRING DEFAULT ''",
        "file_count": "INT64 DEFAULT 0", "folder_count": "INT64 DEFAULT 0",
        "total_size": "INT64 DEFAULT 0", "lifecycle_state": "STRING DEFAULT 'active'",
        "embedding": f"FLOAT[{vector_dimension}]",
    }
    context_schema = {
        "id": "STRING", "name": "STRING", "description": "STRING DEFAULT ''",
        "scope": "STRING DEFAULT 'custom'", "tags": "STRING DEFAULT ''",
        "metadata_json": "STRING DEFAULT '{}'",
        "created_at": "DOUBLE", "lifecycle_state": "STRING DEFAULT 'active'",
        "relation_ids": "STRING DEFAULT '[]'",
    }

    taxon_schema = {
        "id": "STRING", "name": "STRING", "node_type": "STRING DEFAULT ''",
        "source_file": "STRING DEFAULT ''", "path_hash": "STRING DEFAULT ''",
        "lifecycle_state": "STRING DEFAULT 'active'",
    }

    for name, schema in [("Path", path_schema), ("Folder", folder_schema),
                         ("File", file_schema), ("Layer", layer_schema),
                         ("Context", context_schema),
                         ("TaxonomyNode", taxon_schema)]:
        try:
            graph.create_node_table(name, schema, "id")
            click.echo(f"  Created {name} table")
        except RuntimeError as e:
            if "already exists" in str(e):
                click.echo(f"  {name} table already exists")
            else:
                click.echo(f"  Warning: {name} table creation failed: {e}")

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
            click.echo(f"  Created {name} rel table")
        except RuntimeError as e:
            if "already exists" in str(e):
                click.echo(f"  {name} rel table already exists")
            else:
                click.echo(f"  Warning: {name} rel table creation failed: {e}")

    context_rel_tables = [
        ("CONTEXT_HAS_FILE", "Context", "File", {"role": "STRING DEFAULT ''", "added_at": "DOUBLE", "metadata_json": "STRING DEFAULT '{}'"}),
        ("CONTEXT_HAS_FOLDER", "Context", "Folder", {"role": "STRING DEFAULT ''", "added_at": "DOUBLE", "metadata_json": "STRING DEFAULT '{}'"}),
        ("CONTEXT_HAS_LAYER", "Context", "Layer", {"role": "STRING DEFAULT ''", "added_at": "DOUBLE", "metadata_json": "STRING DEFAULT '{}'"}),
        ("CONTEXT_HAS_PATH", "Context", "Path", {"role": "STRING DEFAULT ''", "added_at": "DOUBLE", "metadata_json": "STRING DEFAULT '{}'"}),
        ("CONTEXT_HAS_TAXONOMYNODE", "Context", "TaxonomyNode", {"role": "STRING DEFAULT ''", "added_at": "DOUBLE", "metadata_json": "STRING DEFAULT '{}'"}),
    ]

    extra_rels = [
        ("FILE_HAS_TAXONOMYNODE", "File", "TaxonomyNode", {}),
        ("FOLDER_HAS_TAXONOMYNODE", "Folder", "TaxonomyNode", {}),
    ]
    for name, src, dst, props in context_rel_tables + extra_rels:
        try:
            graph.create_rel_table(name, src, dst, props)
            click.echo(f"  Created {name} rel table")
        except RuntimeError as e:
            if "already exists" in str(e):
                click.echo(f"  {name} rel table already exists")

    vi = FaissVectorIndexAdapter(vector_dimension, vector_metric)
    vi_path = os.path.join(os.path.dirname(db) or ".", f"vector_index_{vector_dimension}.faiss")
    vi.save(vi_path)

    graph.close()
    click.echo(f"\nInitialized Stratum project at {db}")
    click.echo(f"Vector index: {vi_path}")


# ──────────────────────────────────────────────
# 10. EMBEDDING
# ──────────────────────────────────────────────

@cli.group()
def embed():
    """Embed text into vector representations."""


@embed.command()
@click.argument("text")
@click.option("--model-dir", default=None)
@click.option("--model-name", default=None)
@click.pass_context
def single(ctx, text, model_dir, model_name):
    """Embed a single text string."""
    embedder = _get_embedder()
    try:
        vec = embedder.embed([text])[0]
        click.echo(f"dim={len(vec)} vec={vec.tolist()[:10]}... (truncated)")
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@embed.command()
@click.argument("file", type=click.Path(exists=True))
@click.pass_context
def batch(ctx, file):
    """Batch-embed texts from file (one per line)."""
    embedder = _get_embedder()
    try:
        with open(file, encoding="utf-8", errors="ignore") as f:
            lines = [l.rstrip("\n") for l in f if l.strip()]
        vecs = embedder.embed(lines)
        click.echo(f"Embedded {len(lines)} texts, dim={vecs.shape[1]}")
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


# ──────────────────────────────────────────────
# 11. VECTOR INDEX
# ──────────────────────────────────────────────

@cli.group(name="index")
def index_group():
    """Manage vector index."""


@index_group.command()
@click.pass_context
def status(ctx):
    """Show vector index info."""
    vi = _get_vector_index(ctx)
    if vi:
        click.echo(f"size={vi.size}")
    else:
        click.echo("No vector index loaded")


@index_group.command()
@click.argument("path", type=click.Path())
@click.pass_context
def save(ctx, path):
    """Save FAISS index to disk."""
    vi = _get_vector_index(ctx)
    if not vi:
        click.echo("No vector index loaded", err=True)
        sys.exit(1)
    try:
        vi.save(path)
        click.echo(f"Saved to {path}")
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@index_group.command()
@click.argument("path", type=click.Path(exists=True))
@click.pass_context
def load(ctx, path):
    """Load FAISS index from disk."""
    try:
        vi = FaissVectorIndexAdapter(384, "ip")
        vi.load(path)
        click.echo(f"Loaded from {path}, size={vi.size}")
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


# ──────────────────────────────────────────────
# 12. PIPELINE RUN HISTORY
# ──────────────────────────────────────────────

@cli.group(name="run")
def run_group():
    """Pipeline run history."""


@run_group.command()
@click.argument("pipeline_name", required=False)
@click.option("--limit", default=10, type=int)
@click.pass_context
def history(ctx, pipeline_name, limit):
    """Show run history for a pipeline."""
    graph = _get_graph(ctx)
    cm = _get_cache_manager(ctx, graph)
    try:
        if pipeline_name:
            entries = cm.run_state.get_history(pipeline_name, limit=limit)
        else:
            entries = []
            for p in ["path", "content", "taxonomy"]:
                entries.extend(cm.run_state.get_history(p, limit=limit))
            entries = sorted(entries, key=lambda e: e.started_at, reverse=True)[:limit]
        rows = [
            {"pipeline": e.pipeline_name, "timestamp": e.started_at,
             "status": e.status, "message": f"created={e.nodes_created} updated={e.nodes_updated}"}
            for e in entries
        ]
        _echo_table(["pipeline", "timestamp", "status", "message"], rows)
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


# ──────────────────────────────────────────────
# 13. LOAD
# ──────────────────────────────────────────────

@cli.command()
@click.argument("source", type=click.Path(exists=True))
@click.option("--pattern", default="*")
@click.option("--recursive/--no-recursive", default=True)
@click.option("--loader", type=click.Choice(["disk", "directory"]), default="disk")
@click.pass_context
def load(ctx, source, pattern, recursive, loader):
    """Load content from disk files."""
    loader_inst = DiskFileLoader(file_pattern=pattern) if loader == "disk" else DirectoryLoader(file_pattern=pattern, recursive=recursive)
    try:
        items = loader_inst.load(source)
        click.echo(f"Loaded {len(items)} items from {source}")
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


# ──────────────────────────────────────────────
# 14. TAXONOMY (top-level)
# ──────────────────────────────────────────────

@cli.group()
def taxonomy():
    """Manage taxonomy graphs."""


@taxonomy.command()
@click.argument("source_file", type=click.Path(exists=True))
@click.option("--node-types", default=None, help="Filter node types")
@click.pass_context
def build(ctx, source_file, node_types):
    """Build/load a taxonomy graph from source."""
    graph = _get_graph(ctx)
    embedder = _get_embedder()
    vi = _get_vector_index(ctx) or FaissVectorIndexAdapter(384, "ip")

    try:
        tax_graph = TaxonomyGraph()
        tax_graph.load(source_file)
        pipeline = TaxonomyIngestionPipeline(
            embedder=embedder,
            graph=graph,
            vector_index=vi,
            loader=TaxonomyLoader(),
        )
        result = pipeline.run(source=tax_graph)
        _echo_json(result)
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


# ──────────────────────────────────────────────
# 15. WATCH
# ──────────────────────────────────────────────

@cli.group()
def watch():
    """Watch filesystem for changes and auto-sync to graph."""


@watch.command()
@click.argument("entry_point", type=click.Path(exists=True))
@click.option("--patterns", default="", help="File extension patterns (.py,.md,.json)")
@click.option("--debounce", default=1.0, type=float, help="Debounce seconds")
@click.option("--daemon/--one-shot", default=False, help="Run as daemon vs one batch")
@click.option("--db", default=None, help="Kuzu database path (overrides global)")
@click.option("--cache/--no-cache", default=True, help="Enable cache filtering")
@click.pass_context
def start(ctx, entry_point, patterns, debounce, daemon, db, cache):
    """Watch a directory tree and auto-sync changes to the graph."""
    if db:
        ctx.obj["db"] = db
    graph = _get_graph(ctx)
    cm = _get_cache_manager(ctx, graph) if cache else None
    if cm is not None:
        cm.initialize()
    pattern_set = set(p.strip() for p in patterns.split(",")) if patterns else None

    if daemon:
        watcher = FileSystemWatcherDaemon(
            entry_point=entry_point,
            graph=graph,
            cache_manager=cm,
            file_patterns=pattern_set,
            debounce=debounce,
            callback=None,
        )
        watcher.start()
        click.echo(f"Watching {entry_point}... Ctrl+C to stop")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            watcher.stop()
            click.echo("\nStopped")
    else:
        stage = FileSystemWatcherStage(
            entry_point=entry_point,
            graph=graph,
            cache_manager=cm,
            file_patterns=pattern_set,
            debounce_seconds=debounce,
        )
        try:
            result = stage.execute({"mode": "one-shot"})
            _echo_json(result)
        except Exception as e:
            click.echo(f"Error: {e}", err=True)
            sys.exit(1)


@watch.command()
@click.pass_context
def status(ctx):
    """Show if a watcher is active."""
    daemon = get_active_daemon()
    if daemon is not None and daemon.is_alive():
        click.echo("Watcher is active")
        click.echo(f"  Entry point: {daemon.entry_point}")
    else:
        click.echo("No active watcher")


# ──────────────────────────────────────────────
# Entry point
# ──────────────────────────────────────────────
if __name__ == "__main__":
    cli()
