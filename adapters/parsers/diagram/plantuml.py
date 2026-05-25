from __future__ import annotations

import re
from typing import Any

from adapters.parsers import DiagramParser, ParsedArtifact


class PlantUmlParser(DiagramParser):
    def parse(self, content: str, source_path: str, /) -> list[ParsedArtifact]:
        artifacts: list[ParsedArtifact] = []

        blocks = re.findall(
            r'@startuml[^\n]*\n(.*?)@enduml',
            content,
            re.DOTALL | re.IGNORECASE,
        )

        if not blocks and re.search(
            r'(?:class|interface|usecase|actor|state|component|entity|stereotype)\b',
            content,
            re.IGNORECASE,
        ):
            blocks = [content]

        for block in blocks:
            block = block.strip()
            if not block:
                continue

            diagram_type = self._detect_diagram_type(block)
            block_line_span = self._find_block_lines(content, block)

            element_artifacts = self._extract_classes(block, source_path, block_line_span[0])
            relation_artifacts = self._extract_relationships(block, source_path, block_line_span[0])
            note_artifacts = self._extract_notes(block, source_path, block_line_span[0])

            child_count = len(element_artifacts) + len(relation_artifacts) + len(note_artifacts)
            artifacts.extend(element_artifacts)
            artifacts.extend(relation_artifacts)
            artifacts.extend(note_artifacts)

            artifacts.append(ParsedArtifact(
                parser_name="PlantUmlParser",
                content=block,
                artifact_type="diagram_container",
                line_span=block_line_span,
                metadata={
                    "source_path": source_path,
                    "diagram_type": diagram_type,
                    "element_count": child_count,
                },
            ))

        return artifacts

    def _detect_diagram_type(self, block: str) -> str:
        if re.search(r'\b(?:class|interface|abstract|enum|entity)\b', block, re.IGNORECASE):
            return "class_diagram"
        if re.search(r'\b(?:usecase|actor)\b', block, re.IGNORECASE):
            return "usecase_diagram"
        if re.search(r'\bstate\b', block, re.IGNORECASE) or re.search(r'\[\*\]', block):
            return "state_diagram"
        if re.search(r'\b(?:component|package|node|artifact)\b', block, re.IGNORECASE):
            return "component_diagram"
        if re.search(r'->|-->|start\b|stop\b', block):
            return "sequence_diagram"
        return "general_diagram"

    def _extract_classes(self, block: str, source_path: str, block_start_line: int) -> list[ParsedArtifact]:
        artifacts: list[ParsedArtifact] = []
        block_lines = block.splitlines()
        i = 0
        while i < len(block_lines):
            line = block_lines[i].strip()
            m = re.match(
                r'^(?:abstract\s+)?(class|interface|enum|entity|stereotype)\s+(\w+)(?:\s*<<(\w+)>>)?\s*\{?\s*$',
                line,
            )
            if m:
                element_type = m.group(1)
                element_name = m.group(2)
                stereotype = m.group(3) or ""
                start_in_block = i

                if line.endswith('{'):
                    members: list[str] = []
                    brace_depth = 1
                    i += 1
                    while i < len(block_lines) and brace_depth > 0:
                        stripped = block_lines[i].strip()
                        brace_depth += stripped.count('{')
                        brace_depth -= stripped.count('}')
                        if brace_depth > 0 and stripped:
                            members.append(stripped)
                        i += 1
                    end_in_block = i
                else:
                    members = []
                    end_in_block = i + 1

                artifacts.append(ParsedArtifact(
                    parser_name="PlantUmlParser",
                    content='\n'.join(block_lines[start_in_block:end_in_block]),
                    artifact_type="diagram_element",
                    line_span=(
                        block_start_line + start_in_block,
                        block_start_line + end_in_block - 1,
                    ),
                    metadata={
                        "source_path": source_path,
                        "element_name": element_name,
                        "element_type": element_type,
                        "stereotype": stereotype,
                        "members": members,
                    },
                ))

                if not line.endswith('{'):
                    i += 1
            else:
                i += 1

        return artifacts

    def _extract_relationships(self, block: str, source_path: str, block_start_line: int) -> list[ParsedArtifact]:
        artifacts: list[ParsedArtifact] = []
        for m in re.finditer(
            r'(\w+(?:\.\w+)*)\s*([<o\*]?[-.~]+[|>][-.~>]*|[<o\*]?[-.~]{2,}[-.~>]*|<[|]?[-.~]+)\s*(\w+(?:\.\w+)*)(?:\s*:\s*(.+))?',
            block,
        ):
            source = m.group(1)
            target = m.group(3)
            symbol = m.group(2)
            label = (m.group(4) or "").strip()

            line_offset = block[:m.start()].count('\n')
            artifacts.append(ParsedArtifact(
                parser_name="PlantUmlParser",
                content=m.group(0),
                artifact_type="diagram_relation",
                line_span=(
                    block_start_line + line_offset,
                    block_start_line + line_offset,
                ),
                metadata={
                    "source_path": source_path,
                    "source": source,
                    "target": target,
                    "relation_symbol": symbol,
                    "label": label,
                },
            ))
        return artifacts

    def _extract_notes(self, block: str, source_path: str, block_start_line: int) -> list[ParsedArtifact]:
        artifacts: list[ParsedArtifact] = []
        for m in re.finditer(
            r'note\s+(?:(?:top|bottom|left|right)\s+of\s+)?(\w+)\s*\n(.*?)\nend\s+note',
            block,
            re.DOTALL,
        ):
            target = m.group(1)
            note_text = m.group(2).strip()

            line_offset = block[:m.start()].count('\n')
            note_line_count = m.group(0).count('\n')
            artifacts.append(ParsedArtifact(
                parser_name="PlantUmlParser",
                content=m.group(0),
                artifact_type="diagram_note",
                line_span=(
                    block_start_line + line_offset,
                    block_start_line + line_offset + note_line_count,
                ),
                metadata={
                    "source_path": source_path,
                    "target_element": target,
                    "note_text": note_text,
                },
            ))
        return artifacts

    @staticmethod
    def _find_block_lines(content: str, block: str) -> tuple[int, int]:
        idx = content.find(block)
        if idx == -1:
            return (1, 1)
        before = content[:idx]
        start_line = before.count('\n') + 1
        end_line = start_line + block.count('\n')
        return (start_line, end_line)
