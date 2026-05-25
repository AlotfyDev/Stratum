from __future__ import annotations

from adapters.parsers import GenericParser, ParsedArtifact


class RawGenericParser(GenericParser):
    def parse(self, content: str, source_path: str, /) -> list[ParsedArtifact]:
        lines = content.splitlines()
        return [ParsedArtifact(
            parser_name="RawGenericParser",
            content=content,
            artifact_type="raw",
            line_span=(1, len(lines) or 1),
            metadata={"source_path": source_path},
        )]
