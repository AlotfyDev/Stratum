# Parser Architecture — Design Spec

## Separation of Concerns

Parser is a **separate layer** from Loader. Loader returns raw bytes/path; Parser returns structured artifacts.

## Core Abstraction

```python
class Parser(ABC):
    @abstractmethod
    def parse(self, content: str, source_path: str, /) -> list[ParsedArtifact]:
        ...
```

Every `parse()` call returns **multiple** artifacts per file (a markdown file may produce prose blocks + code blocks + diagram blocks).

## `ParsedArtifact` Dataclass

```python
@dataclass
class ParsedArtifact:
    parser_name: str           # which parser produced it
    content: str               # extracted text
    artifact_type: str         # "prose" | "code" | "diagram" | "table" | ...
    line_span: tuple[int, int] # start_line, end_line (1-indexed, inclusive)
    metadata: dict             # source_path, page_numbers, language (code), diagram_type, ...
```

## Parser Category ABCs (ABSTRACT — NEVER concrete)

| ABC | File types | Purpose |
|-----|-----------|---------|
| `MarkdownParser(Parser)` | `.md` | Split prose vs code blocks vs diagram blocks |
| `CodeParser(Parser)` | `.py`, `.js`, `.rs`, ... | Extract docstrings, imports, symbols |
| `DiagramParser(Parser)` | `.puml`, `.mmd`, `.drawio` | Parse diagram DSL |
| `PDFParser(Parser)` | `.pdf` | Extract text via Docling/LiteParse (CPU) |
| `GenericParser(Parser)` | `*` | Fallback — read content as raw text |

**Why ABC, not concrete:**

- Multiple strategies per format (PythonParser: docstring-based vs AST-based)
- Future providers unknown — `class PythonASTParser(PythonParser)` must not require modifying existing code
- Open/Closed Principle: extend, don't modify

## Default Concrete Implementations

```python
class MarkdownStructuredParser(MarkdownParser):
    # regex/state machine to identify prose, fenced code, diagram blocks
    # YAML frontmatter extraction
    # line_span tracked per block

class PythonParser(CodeParser):
    # Template method pattern:
    #   _extract_docstrings(self, tree) -> list[ParsedArtifact]
    #   _extract_imports(self, tree)    -> list[ParsedArtifact]
    #   _extract_structure(self, tree)  -> list[ParsedArtifact]
    # Uses ast.parse(); blocks get line_span from AST node positions

class PlantUmlParser(DiagramParser):
    # Reads @startuml/@enduml blocks
    # artifact_type = "diagram", metadata = {"diagram_type": "plantuml"}

class DoclingPDFParser(PDFParser):
    # Wraps IBM Docling (CPU-only pipeline)
    # One artifact per page or merged; metadata["page_numbers"]

class RawGenericParser(GenericParser):
    # content as-is, single ParsedArtifact, artifact_type="raw"
```

## Registration Contract

Concrete parsers register against their **abstract parent** via `ParserRouter`. The router never knows about concrete classes. This enables swapping strategies at configuration time:

```python
# config/parsers.yaml
parsers:
  ".py":
    - PythonParser           # resolves to concrete via dependency injection
  ".js":
    - JavaScriptParser
  ".md":
    - MarkdownStructuredParser
```
