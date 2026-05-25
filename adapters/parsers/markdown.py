from __future__ import annotations

from adapters.parsers import MarkdownParser, ParsedArtifact


class MarkdownStructuredParser(MarkdownParser):
    """Parse markdown content into structured artifacts."""

    def parse(self, content: str, source_path: str, /) -> list[ParsedArtifact]:
        lines = content.splitlines()
        artifacts: list[ParsedArtifact] = []
        n = len(lines)
        i = 0

        frontmatter_end = -1
        if n > 0 and lines[0] == "---":
            j = 1
            while j < n and lines[j] != "---":
                j += 1
            if j < n:
                artifacts.append(ParsedArtifact(
                    parser_name="MarkdownStructuredParser",
                    content="\n".join(lines[1:j]),
                    artifact_type="frontmatter",
                    line_span=(1, j + 1),
                    metadata={"source_path": source_path},
                ))
                frontmatter_end = j
                i = j + 1
            else:
                i = 0
        else:
            i = 0

        prose_lines: list[tuple[int, str]] = []

        def flush_prose() -> None:
            if not prose_lines:
                return
            para_start = 0
            for idx, (line_num, line) in enumerate(prose_lines):
                if line == "":
                    if idx > para_start:
                        para = prose_lines[para_start:idx]
                        artifacts.append(ParsedArtifact(
                            parser_name="MarkdownStructuredParser",
                            content="\n".join(l[1] for l in para),
                            artifact_type="prose",
                            line_span=(para[0][0] + 1, para[-1][0] + 1),
                            metadata={"source_path": source_path},
                        ))
                    para_start = idx + 1
            if para_start < len(prose_lines):
                para = prose_lines[para_start:]
                artifacts.append(ParsedArtifact(
                    parser_name="MarkdownStructuredParser",
                    content="\n".join(l[1] for l in para),
                    artifact_type="prose",
                    line_span=(para[0][0] + 1, para[-1][0] + 1),
                    metadata={"source_path": source_path},
                ))
            prose_lines.clear()

        while i < n:
            line = lines[i]
            if line.startswith("```"):
                flush_prose()
                fence_lang = line[3:].strip()
                start = i
                i += 1
                code_lines = []
                while i < n and not lines[i].startswith("```"):
                    code_lines.append(lines[i])
                    i += 1
                end = i
                if i < n:
                    i += 1

                if fence_lang.lower() in ("plantuml", "puml", "mermaid", "mmd"):
                    artifacts.append(ParsedArtifact(
                        parser_name="MarkdownStructuredParser",
                        content="\n".join(code_lines),
                        artifact_type="diagram",
                        line_span=(start + 1, end + 1),
                        metadata={"source_path": source_path, "diagram_type": fence_lang},
                    ))
                else:
                    artifacts.append(ParsedArtifact(
                        parser_name="MarkdownStructuredParser",
                        content="\n".join(code_lines),
                        artifact_type="code",
                        line_span=(start + 1, end + 1),
                        metadata={"source_path": source_path, "language": fence_lang or ""},
                    ))
            else:
                prose_lines.append((i, line))
                i += 1

        flush_prose()
        return artifacts
