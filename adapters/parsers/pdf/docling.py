from __future__ import annotations

from adapters.parsers import PDFParser, ParsedArtifact


class DoclingPDFParser(PDFParser):
    def parse(self, content: str, source_path: str, /) -> list[ParsedArtifact]:
        return [ParsedArtifact(
            parser_name="DoclingPDFParser",
            content=content,
            artifact_type="text",
            line_span=(1, 1),
            metadata={"source_path": source_path},
        )]
