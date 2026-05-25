"""
Distribution Reports — quantitative aggregation queries for file system structure.

All reports return list[dict] and have an optional format_as_text() method.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from adapters.interfaces import GraphDBAdapter

logger = logging.getLogger(__name__)


@dataclass
class Report:
    """A report result with structured data and optional text rendering."""
    title: str
    rows: list[dict[str, Any]]
    columns: list[str] = field(default_factory=list)

    def to_text(self, width: int = 80) -> str:
        """Render report as formatted text table."""
        if not self.rows or not self.columns:
            return f"# {self.title}\n(empty)\n"

        col_widths = {}
        for col in self.columns:
            header = str(col)
            max_val = max(
                len(str(row.get(col, ""))) for row in self.rows
            ) if self.rows else 0
            col_widths[col] = max(len(header), max_val, 5)

        lines = [f"# {self.title}", ""]
        header_line = " | ".join(
            str(col).ljust(col_widths[col]) for col in self.columns
        )
        lines.append(header_line)
        lines.append("-+-".join("-" * col_widths[col] for col in self.columns))

        for row in self.rows:
            line = " | ".join(
                str(row.get(col, "")).ljust(col_widths[col]) for col in self.columns
            )
            lines.append(line)

        lines.append("")
        lines.append(f"({len(self.rows)} rows)")
        return "\n".join(lines)


class DistributionReporter:
    """Pre-built distribution reports for the file system structure."""

    def __init__(self, graph: GraphDBAdapter):
        self._graph = graph

    def layer_summary(self) -> Report:
        """Files, folders, and total size per layer level."""
        rows = self._graph.execute("""
            MATCH (l:Layer)
            RETURN l.level AS level, l.name AS name,
                   l.file_count AS file_count,
                   l.folder_count AS folder_count,
                   l.total_size AS total_size
            ORDER BY l.level
        """) or []
        return Report(
            title="Layer Summary",
            rows=rows,
            columns=["level", "name", "file_count", "folder_count", "total_size"],
        )

    def extension_distribution(self) -> Report:
        """File count and total size grouped by extension."""
        rows = self._graph.execute("""
            MATCH (f:File)
            WHERE f.extension IS NOT NULL AND f.extension <> ''
            RETURN f.extension AS extension,
                   COUNT(*) AS count,
                   SUM(f.file_size) AS total_size
            ORDER BY count DESC
        """) or []
        return Report(
            title="Extension Distribution",
            rows=rows,
            columns=["extension", "count", "total_size"],
        )

    def context_membership(self) -> Report:
        """Context names with participant counts by type."""
        contexts = self._graph.execute("MATCH (c:Context) RETURN c.id AS id, c.name AS name") or []
        rows = []
        for ctx in contexts:
            files = self._graph.execute(
                "MATCH (c:Context {id: $id})-[:CONTEXT_HAS_FILE]->(f:File) RETURN COUNT(*) AS cnt",
                {"id": ctx["id"]}
            ) or [{"cnt": 0}]
            folders = self._graph.execute(
                "MATCH (c:Context {id: $id})-[:CONTEXT_HAS_FOLDER]->(f:Folder) RETURN COUNT(*) AS cnt",
                {"id": ctx["id"]}
            ) or [{"cnt": 0}]
            layers = self._graph.execute(
                "MATCH (c:Context {id: $id})-[:CONTEXT_HAS_LAYER]->(l:Layer) RETURN COUNT(*) AS cnt",
                {"id": ctx["id"]}
            ) or [{"cnt": 0}]
            rows.append({
                "context": ctx["name"],
                "files": files[0]["cnt"],
                "folders": folders[0]["cnt"],
                "layers": layers[0]["cnt"],
            })
        return Report(
            title="Context Membership",
            rows=rows,
            columns=["context", "files", "folders", "layers"],
        )

    def depth_histogram(self) -> Report:
        """Number of paths at each depth level."""
        rows = self._graph.execute("""
            MATCH (p:Path)
            RETURN p.depth AS depth,
                   COUNT(*) AS path_count
            ORDER BY depth
        """) or []
        return Report(
            title="Depth Histogram",
            rows=rows,
            columns=["depth", "path_count"],
        )

    def lifecycle_state_summary(self) -> Report:
        """Count of nodes by lifecycle_state across all types."""
        tables = ["File", "Folder", "Layer", "Path", "Context", "TaxonomyNode"]
        rows = []
        for tbl in tables:
            try:
                r = self._graph.execute(f"""
                    MATCH (n:{tbl})
                    RETURN n.lifecycle_state AS state, COUNT(*) AS count
                    ORDER BY state
                """) or []
                total = sum(rr.get("count", 0) for rr in r)
                if total > 0:
                    for rr in r:
                        rr["node_type"] = tbl
                        rows.append(rr)
            except Exception:
                pass
        return Report(
            title="Lifecycle State Summary",
            rows=rows,
            columns=["node_type", "state", "count"],
        )

    def layer_distribution_by_extension(self) -> Report:
        """Cross of layer level vs file extension."""
        rows = self._graph.execute("""
            MATCH (l:Layer)-[:LAYER_HAS_PATH]->(p:Path)<-[:FILE_HAS_PATH]-(f:File)
            WHERE f.extension IS NOT NULL AND f.extension <> ''
            RETURN l.level AS layer_level,
                   f.extension AS extension,
                   COUNT(*) AS count,
                   SUM(f.file_size) AS total_size
            ORDER BY layer_level, count DESC
        """) or []
        return Report(
            title="Layer x Extension Distribution",
            rows=rows,
            columns=["layer_level", "extension", "count", "total_size"],
        )

    def folder_size_ranking(self, limit: int = 10) -> Report:
        """Folders ranked by total file size (recursive)."""
        rows = self._graph.execute("""
            MATCH (f:Folder)-[:FOLDER_CONTAINS_FILE]->(c:File)
            RETURN f.name AS folder_name,
                   COUNT(c) AS file_count,
                   SUM(c.file_size) AS total_size
            ORDER BY total_size DESC
            LIMIT $lim
        """, {"lim": limit}) or []
        return Report(
            title=f"Top {limit} Folders by Size",
            rows=rows,
            columns=["folder_name", "file_count", "total_size"],
        )

    def orphan_files(self) -> Report:
        """Files with no parent folder (should be 0 in a well-structured system)."""
        rows = self._graph.execute("""
            MATCH (f:File)
            WHERE NOT EXISTS { MATCH (:Folder)-[:FOLDER_CONTAINS_FILE]->(f) }
            RETURN f.name AS name, f.extension AS extension, f.file_size AS file_size
        """) or []
        return Report(
            title="Orphan Files (No Parent Folder)",
            rows=rows,
            columns=["name", "extension", "file_size"],
        )

    def all_reports(self) -> dict[str, Report]:
        """Run all reports and return dict keyed by name."""
        return {
            "layer_summary": self.layer_summary(),
            "extension_distribution": self.extension_distribution(),
            "context_membership": self.context_membership(),
            "depth_histogram": self.depth_histogram(),
            "lifecycle_state_summary": self.lifecycle_state_summary(),
            "layer_distribution_by_extension": self.layer_distribution_by_extension(),
            "folder_size_ranking": self.folder_size_ranking(),
            "orphan_files": self.orphan_files(),
        }
