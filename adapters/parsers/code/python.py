from __future__ import annotations

import ast
from typing import Any

from adapters.parsers import CodeParser, ParsedArtifact
from adapters.parsers.code.strategies import (
    ASTParseStrategy,
    AssignmentStrategy,
    ClassStrategy,
    ControlFlowStrategy,
    DocstringStrategy,
    FunctionStrategy,
    ImportStrategy,
    PatternStrategy,
    SymbolStrategy,
)

_DEFAULT_STRATEGIES: list[ASTParseStrategy] = [
    DocstringStrategy(),
    ImportStrategy(),
    ClassStrategy(),
    FunctionStrategy(),
    AssignmentStrategy(),
    PatternStrategy(),
    SymbolStrategy(),
    ControlFlowStrategy(),
]


class PythonParser(CodeParser):
    """AST-based Python parser that uses composable strategies."""

    def __init__(self, strategies: list[ASTParseStrategy] | None = None) -> None:
        self._strategies: list[ASTParseStrategy] = (
            strategies if strategies is not None else list(_DEFAULT_STRATEGIES)
        )

    def parse(self, content: str, source_path: str, /) -> list[ParsedArtifact]:
        if not content.strip():
            return []

        tree = ast.parse(content, filename=source_path)
        artifacts: list[ParsedArtifact] = []

        for strategy in self._strategies:
            artifacts.extend(strategy.extract(content, tree, source_path))

        artifacts.sort(key=lambda a: (a.line_span[0], a.line_span[1]))
        return artifacts
