from __future__ import annotations

import re
from typing import Any

from adapters.parsers import DiagramParser, ParsedArtifact


class DotParser(DiagramParser):
    def parse(self, content: str, source_path: str, /) -> list[ParsedArtifact]:
        artifacts: list[ParsedArtifact] = []

        cleaned = self._strip_comments(content)
        cleaned = cleaned.strip()
        if not cleaned:
            return artifacts

        pattern = re.compile(
            r'\b(strict\s+)?(graph|digraph)\b\s+'
            r'([a-zA-Z_]\w*|\d+|"[^"]*")?\s*\{'
        )

        for m in pattern.finditer(cleaned):
            strict = bool(m.group(1))
            graph_type = m.group(2)
            graph_name = m.group(3) or ""
            if graph_name:
                graph_name = graph_name.strip('"')

            brace_start = m.end() - 1
            brace_end = self._find_matching_brace(cleaned, brace_start)
            if brace_end == -1:
                continue

            block_text = cleaned[brace_start + 1 : brace_end]

            start_line = cleaned[:m.start()].count('\n') + 1
            end_line = start_line + cleaned[brace_start:brace_end + 1].count('\n')

            block_artifacts = self._parse_block(
                block_text, graph_type, strict, graph_name,
                source_path, start_line, "graph",
            )
            artifacts.extend(block_artifacts)

        return artifacts

    def _strip_comments(self, text: str) -> str:
        text = re.sub(r'//[^\n]*', '', text)
        text = re.sub(r'/\*.*?\*/', '', text, flags=re.DOTALL)
        return text

    def _find_matching_brace(self, text: str, start: int) -> int:
        if start >= len(text) or text[start] != '{':
            return -1
        depth = 1
        i = start + 1
        while i < len(text) and depth > 0:
            if text[i] == '{':
                depth += 1
            elif text[i] == '}':
                depth -= 1
            elif text[i] in '"\'':
                quote = text[i]
                i += 1
                while i < len(text) and text[i] != quote:
                    if text[i] == '\\':
                        i += 1
                    i += 1
            i += 1
        return i - 1 if depth == 0 else -1

    def _find_matching_bracket(self, text: str, start: int) -> int:
        if start >= len(text) or text[start] != '[':
            return -1
        depth = 1
        i = start + 1
        while i < len(text) and depth > 0:
            if text[i] == '[':
                depth += 1
            elif text[i] == ']':
                depth -= 1
            elif text[i] in '"\'':
                quote = text[i]
                i += 1
                while i < len(text) and text[i] != quote:
                    if text[i] == '\\':
                        i += 1
                    i += 1
            i += 1
        return i - 1 if depth == 0 else -1

    def _parse_block(
        self, block_text: str, graph_type: str, strict: bool,
        container_name: str, source_path: str, base_line: int,
        container_type: str,
        include_container: bool = True,
    ) -> list[ParsedArtifact]:
        artifacts: list[ParsedArtifact] = []

        statements = self._split_statements(block_text)

        node_count = 0
        edge_count = 0
        subgraph_count = 0

        for stmt, stmt_offset in statements:
            stmt = stmt.strip()
            if not stmt:
                continue

            stmt_start_line = base_line + stmt_offset

            if stmt.startswith('subgraph ') or stmt.startswith('{'):
                sub_artifacts = self._parse_subgraph_stmt(
                    stmt, graph_type, strict, source_path, stmt_start_line,
                )
                sg_count = sum(
                    1 for a in sub_artifacts
                    if a.artifact_type == "diagram_container"
                    and a.metadata.get("container_type") == "subgraph"
                )
                ec = sum(1 for a in sub_artifacts if a.artifact_type == "diagram_relation")
                nc = sum(1 for a in sub_artifacts if a.artifact_type == "diagram_element")
                subgraph_count += sg_count
                edge_count += ec
                node_count += nc
                artifacts.extend(sub_artifacts)
            elif '->' in stmt or '--' in stmt:
                rels = self._parse_edge_stmt(
                    stmt, graph_type, source_path, stmt_start_line,
                )
                edge_count += len(rels)
                artifacts.extend(rels)
            elif re.match(r'\s*(graph|node|edge)\s+\[', stmt, re.DOTALL):
                attr = self._parse_attr_stmt(stmt, source_path, stmt_start_line)
                if attr:
                    artifacts.append(attr)
            elif self._is_assignment(stmt):
                attr = self._parse_assignment_stmt(stmt, source_path, stmt_start_line)
                if attr:
                    artifacts.append(attr)
            else:
                elem = self._parse_node_stmt(
                    stmt, graph_type, source_path, stmt_start_line,
                )
                if elem:
                    node_count += 1
                    artifacts.append(elem)

        if include_container:
            block_end_line = base_line + block_text.count('\n')
            artifacts.append(ParsedArtifact(
                parser_name="DotParser",
                content=block_text,
                artifact_type="diagram_container",
                line_span=(base_line, block_end_line),
                metadata={
                    "graph_name": container_name,
                    "graph_type": graph_type,
                    "strict": strict,
                    "container_type": container_type,
                    "node_count": node_count,
                    "edge_count": edge_count,
                    "subgraph_count": subgraph_count,
                },
            ))

        return artifacts

    def _split_statements(self, text: str) -> list[tuple[str, int]]:
        stmts: list[tuple[str, int]] = []
        buf: list[str] = []
        i = 0
        start_of_stmt = 0

        def flush():
            s = ''.join(buf).strip()
            if s:
                offset = text[:start_of_stmt].count('\n')
                stmts.append((s, offset))

        while i < len(text):
            c = text[i]
            if c == '}':
                flush()
                break
            elif c == ';':
                flush()
                buf = []
                i += 1
                start_of_stmt = i
            elif c == '\n':
                flush()
                buf = []
                i += 1
                start_of_stmt = i
            elif c in ' \t\r':
                buf.append(c)
                i += 1
            elif c == '{':
                buf.append(c)
                i += 1
                depth = 1
                while i < len(text) and depth > 0:
                    if text[i] == '{':
                        depth += 1
                    elif text[i] == '}':
                        depth -= 1
                    elif text[i] in '"\'':
                        quote = text[i]
                        buf.append(text[i])
                        i += 1
                        while i < len(text) and text[i] != quote:
                            if text[i] == '\\':
                                buf.append(text[i])
                                i += 1
                            buf.append(text[i])
                            i += 1
                        if i < len(text):
                            buf.append(text[i])
                        else:
                            break
                        i += 1
                        continue
                    buf.append(text[i])
                    i += 1
            elif c == '[':
                buf.append(c)
                i += 1
                depth = 1
                while i < len(text) and depth > 0:
                    if text[i] == '[':
                        depth += 1
                    elif text[i] == ']':
                        depth -= 1
                    elif text[i] in '"\'':
                        quote = text[i]
                        buf.append(text[i])
                        i += 1
                        while i < len(text) and text[i] != quote:
                            if text[i] == '\\':
                                buf.append(text[i])
                                i += 1
                            buf.append(text[i])
                            i += 1
                        if i < len(text):
                            buf.append(text[i])
                        else:
                            break
                        i += 1
                        continue
                    buf.append(text[i])
                    i += 1
            elif c in '"\'':
                quote = c
                buf.append(c)
                i += 1
                while i < len(text) and text[i] != quote:
                    if text[i] == '\\':
                        buf.append(text[i])
                        i += 1
                    buf.append(text[i])
                    i += 1
                if i < len(text):
                    buf.append(text[i])
                    i += 1
            else:
                buf.append(c)
                i += 1

        flush()
        return stmts

    def _parse_subgraph_stmt(
        self, stmt: str, graph_type: str, strict: bool,
        source_path: str, base_line: int,
    ) -> list[ParsedArtifact]:
        artifacts: list[ParsedArtifact] = []

        inner_brace = stmt.find('{')
        if inner_brace == -1:
            return artifacts

        before_brace = stmt[:inner_brace].strip()
        parts = before_brace.split()
        subgraph_name = ""
        if len(parts) >= 2:
            subgraph_name = parts[1].strip('"')

        brace_end = self._find_matching_brace(stmt, inner_brace)
        if brace_end == -1:
            return artifacts

        block_text = stmt[inner_brace + 1 : brace_end]

        sub_start_line = base_line
        sub_end_line = base_line + stmt.count('\n')

        sub_artifacts = self._parse_block(
            block_text, graph_type, strict, subgraph_name,
            source_path, sub_start_line, "subgraph",
            include_container=False,
        )

        label = ""
        for a in sub_artifacts:
            if (
                a.artifact_type == "diagram_attribute"
                and a.metadata.get("attribute_name") == "label"
                and a.metadata.get("target") == "graph"
            ):
                label = a.metadata.get("attribute_value", "")
                break

        node_count = sum(1 for a in sub_artifacts if a.artifact_type == "diagram_element")
        edge_count = sum(1 for a in sub_artifacts if a.artifact_type == "diagram_relation")
        sg_count = sum(
            1 for a in sub_artifacts
            if a.artifact_type == "diagram_container"
            and a.metadata.get("container_type") == "subgraph"
        )

        artifacts.extend(sub_artifacts)

        artifacts.append(ParsedArtifact(
            parser_name="DotParser",
            content=block_text,
            artifact_type="diagram_container",
            line_span=(sub_start_line, sub_end_line),
            metadata={
                "subgraph_name": subgraph_name,
                "graph_name": subgraph_name,
                "label": label,
                "graph_type": graph_type,
                "strict": strict,
                "container_type": "subgraph",
                "node_count": node_count,
                "edge_count": edge_count,
                "subgraph_count": sg_count,
            },
        ))

        return artifacts

    def _parse_edge_stmt(
        self, stmt: str, graph_type: str,
        source_path: str, base_line: int,
    ) -> list[ParsedArtifact]:
        artifacts: list[ParsedArtifact] = []

        directed = '->' in stmt
        sep = '->' if directed else '--'

        edge_attrs: dict[str, str] = {}
        body = stmt.strip()

        last_close = body.rfind(']')
        if last_close != -1 and last_close == len(body) - 1:
            depth = 0
            open_pos = -1
            for j in range(last_close, -1, -1):
                if body[j] == ']':
                    depth += 1
                elif body[j] == '[':
                    depth -= 1
                    if depth == 0:
                        open_pos = j
                        break
            if open_pos != -1:
                attr_text = body[open_pos + 1 : last_close]
                edge_attrs = self._parse_attrs(attr_text)
                body = body[:open_pos].strip()

        parts = re.split(r'\s*(->|--)\s*', body)
        nodes: list[dict[str, Any]] = []
        for i, part in enumerate(parts):
            if part in ('->', '--'):
                continue
            node_name, node_attrs = self._parse_node_in_edge(part)
            nodes.append({"name": node_name, "attrs": node_attrs})

        label = edge_attrs.get("label", "")

        for i in range(len(nodes) - 1):
            edge_end_line = base_line
            artifacts.append(ParsedArtifact(
                parser_name="DotParser",
                content=f"{nodes[i]['name']} {sep} {nodes[i + 1]['name']}",
                artifact_type="diagram_relation",
                line_span=(base_line, edge_end_line),
                metadata={
                    "source": nodes[i]["name"],
                    "target": nodes[i + 1]["name"],
                    "directed": directed,
                    "label": label,
                    "attributes": dict(edge_attrs),
                },
            ))

        return artifacts

    def _parse_node_in_edge(self, text: str) -> tuple[str, dict[str, str]]:
        text = text.strip()
        node_attrs: dict[str, str] = {}
        name_match = re.match(r'([a-zA-Z_]\w*|\d+|"[^"]*")\s*', text)
        if not name_match:
            return ("", node_attrs)
        node_name = name_match.group(1).strip('"')
        remaining = text[name_match.end():]
        while remaining.strip():
            remaining = remaining.strip()
            if remaining.startswith('['):
                close = self._find_matching_bracket(remaining, 0)
                if close != -1:
                    attrs = self._parse_attrs(remaining[1:close])
                    node_attrs.update(attrs)
                    remaining = remaining[close + 1:]
                else:
                    break
            else:
                break
        return (node_name, node_attrs)

    def _parse_node_stmt(
        self, stmt: str, graph_type: str,
        source_path: str, base_line: int,
    ) -> ParsedArtifact | None:
        stmt = stmt.strip()
        if not stmt:
            return None

        name_match = re.match(r'([a-zA-Z_]\w*|\d+|"[^"]*")\s*', stmt)
        if not name_match:
            return None

        node_name = name_match.group(1).strip('"')
        remaining = stmt[name_match.end():].strip()

        attrs: dict[str, str] = {}
        while remaining:
            if remaining.startswith('['):
                close = self._find_matching_bracket(remaining, 0)
                if close != -1:
                    parsed = self._parse_attrs(remaining[1:close])
                    attrs.update(parsed)
                    remaining = remaining[close + 1:].strip()
                else:
                    break
            else:
                break

        end_line = base_line
        return ParsedArtifact(
            parser_name="DotParser",
            content=stmt,
            artifact_type="diagram_element",
            line_span=(base_line, end_line),
            metadata={
                "element_name": node_name,
                "attributes": attrs,
                "graph_type": graph_type,
            },
        )

    def _parse_attr_stmt(
        self, stmt: str, source_path: str, base_line: int,
    ) -> ParsedArtifact | None:
        m = re.match(r'\s*(graph|node|edge)\s+(\[.*\])\s*;?\s*$', stmt, re.DOTALL)
        if not m:
            return None

        target = m.group(1)
        if target == "node":
            target_key = "node_default"
        elif target == "edge":
            target_key = "edge_default"
        else:
            target_key = "graph"

        content = stmt.strip()
        end_line = base_line
        return ParsedArtifact(
            parser_name="DotParser",
            content=content,
            artifact_type="diagram_attribute",
            line_span=(base_line, end_line),
            metadata={
                "attribute_name": "",
                "attribute_value": content,
                "target": target_key,
            },
        )

    def _parse_assignment_stmt(
        self, stmt: str, source_path: str, base_line: int,
    ) -> ParsedArtifact | None:
        eq_pos = self._find_first_eq_outside_quotes(stmt)
        if eq_pos == -1:
            return None

        name = stmt[:eq_pos].strip()
        value = stmt[eq_pos + 1:].strip()
        if stmt.strip().endswith(';'):
            value = value.rstrip(';').strip()
        value = value.strip('"').strip("'")

        end_line = base_line
        return ParsedArtifact(
            parser_name="DotParser",
            content=stmt,
            artifact_type="diagram_attribute",
            line_span=(base_line, end_line),
            metadata={
                "attribute_name": name,
                "attribute_value": value,
                "target": "graph",
            },
        )

    def _is_assignment(self, stmt: str) -> bool:
        eq_pos = self._find_first_eq_outside_quotes(stmt)
        if eq_pos == -1:
            return False
        before_eq = stmt[:eq_pos]
        return '[' not in before_eq and '"' not in before_eq

    def _parse_attrs(self, text: str) -> dict[str, str]:
        attrs: dict[str, str] = {}
        if not text or not text.strip():
            return attrs

        parts = []
        current: list[str] = []
        depth = 0
        in_quote = None

        for c in text:
            if in_quote:
                current.append(c)
                if c == in_quote:
                    in_quote = None
            elif c in '"\'':
                in_quote = c
                current.append(c)
            elif c == '[':
                depth += 1
                current.append(c)
            elif c == ']':
                depth -= 1
                current.append(c)
            elif c == ',' and depth == 0:
                parts.append(''.join(current).strip())
                current = []
            else:
                current.append(c)

        rest = ''.join(current).strip()
        if rest:
            parts.append(rest)

        for part in parts:
            if not part:
                continue
            eq_pos = self._find_first_eq_outside_quotes(part)
            if eq_pos == -1:
                attrs[part] = ""
            else:
                key = part[:eq_pos].strip()
                value = part[eq_pos + 1:].strip()
                if len(value) >= 2 and value[0] == value[-1] and value[0] in '"\'':
                    value = value[1:-1]
                attrs[key] = value

        return attrs

    def _find_first_eq_outside_quotes(self, text: str) -> int:
        in_quote = None
        for i, c in enumerate(text):
            if in_quote:
                if c == in_quote:
                    in_quote = None
            elif c in '"\'':
                in_quote = c
            elif c == '=':
                return i
        return -1
