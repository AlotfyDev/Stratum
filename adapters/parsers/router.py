from __future__ import annotations

import logging
from typing import Any

from adapters.parsers import (
    CodeParser,
    DiagramParser,
    GenericParser,
    MarkdownParser,
    ParsedArtifact,
    Parser,
    PDFParser,
)
from adapters.parsers.code import PythonParser
from adapters.parsers.diagram import PlantUmlParser
from adapters.parsers.generic import RawGenericParser
from adapters.parsers.markdown import MarkdownStructuredParser
from adapters.parsers.pdf import DoclingPDFParser

logger = logging.getLogger(__name__)


class ParserRouter:
    def __init__(self, registry: dict[type[Parser], type[Parser]] | None = None, /) -> None:
        self._registry: dict[type[Parser], type[Parser]] = (
            registry
            if registry is not None
            else {
                MarkdownParser: MarkdownStructuredParser,
                CodeParser: PythonParser,
                DiagramParser: PlantUmlParser,
                PDFParser: DoclingPDFParser,
                GenericParser: RawGenericParser,
            }
        )

    def register(self, abstract: type[Parser], concrete: type[Parser], /) -> None:
        self._registry[abstract] = concrete

    def route(self, items: list[dict], extensions: dict[str, list[type[Parser]]], /) -> list[ParsedArtifact]:
        artifacts: list[ParsedArtifact] = []
        for item in items:
            path: str = item["path"]
            ext: str = item.get("ext", "")
            content: str = item.get("content") or item.get("raw", "")
            abstract_classes: list[type[Parser]] = extensions.get(ext) or extensions.get("*", [])
            for abstract_cls in abstract_classes:
                concrete_cls = self._registry.get(abstract_cls)
                if concrete_cls is None:
                    logger.warning("No concrete parser registered for %s", abstract_cls.__name__)
                    continue
                parser = concrete_cls()
                for artifact in parser.parse(content, path):
                    if "source_path" not in artifact.metadata or artifact.metadata["source_path"] is None:
                        artifact.metadata["source_path"] = path
                    artifacts.append(artifact)
        return artifacts


class ParsedContentCollector:
    def collect(self, artifacts: list[ParsedArtifact], /) -> list[ParsedArtifact]:
        sorted_artifacts = sorted(
            artifacts,
            key=lambda a: (a.metadata.get("source_path", ""), a.line_span[0]),
        )
        by_source: dict[str, list[ParsedArtifact]] = {}
        for a in sorted_artifacts:
            sp = a.metadata.get("source_path", "")
            by_source.setdefault(sp, []).append(a)
        for sp, group in by_source.items():
            for i in range(1, len(group)):
                prev = group[i - 1]
                curr = group[i]
                if curr.line_span[0] < prev.line_span[1]:
                    logger.warning(
                        "Overlapping line spans in %s: %s %s vs %s %s",
                        sp,
                        prev.artifact_type,
                        prev.line_span,
                        curr.artifact_type,
                        curr.line_span,
                    )
        for idx, artifact in enumerate(sorted_artifacts):
            artifact.metadata["order"] = idx
        return sorted_artifacts
