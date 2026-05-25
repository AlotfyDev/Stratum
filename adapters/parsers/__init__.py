from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class ParsedArtifact:
    parser_name: str
    content: str
    artifact_type: str
    line_span: tuple[int, int]
    metadata: dict = field(default_factory=dict)


class Parser(ABC):
    @abstractmethod
    def parse(self, content: str, source_path: str, /) -> list[ParsedArtifact]:
        ...


class MarkdownParser(Parser, ABC):
    ...


class CodeParser(Parser, ABC):
    ...


class DiagramParser(Parser, ABC):
    ...


class PDFParser(Parser, ABC):
    ...


class GenericParser(Parser, ABC):
    ...


__all__ = [
    "ParsedArtifact",
    "Parser",
    "MarkdownParser",
    "CodeParser",
    "DiagramParser",
    "PDFParser",
    "GenericParser",
]
