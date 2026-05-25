# Router + Collector — Design Spec

## Separation of Concerns

Routing and collection are a **separate layer** from individual Parsers. The Router consumes abstract Parser classes (not concretes) and delegates. The Collector merges results ordered by `line_span`.

## ParserRouter

```python
class ParserRouter:
    def __init__(self, parsers: dict[str, list[type[Parser]]], /):
        # mapping: file extension -> list of abstract Parser classes
        # Example:
        #   {".md": [MarkdownParser], ".py": [CodeParser],
        #    ".puml": [DiagramParser], ".pdf": [PDFParser], "*": [GenericParser]}
        ...

    def route(self, items: list[dict], /) -> list[ParsedArtifact]:
        # Input: items from Loader, each with "path", "ext", "raw"|"content"
        # For each item:
        #   1. Determine extension
        #   2. Get registered abstract Parser list (fallback to "*" if no match)
        #   3. Resolve each abstract class to injected concrete via registry
        #   4. Call concrete.parse(content, path) for each
        #   5. Collect ALL ParsedArtifacts from ALL parsers
        # Returns flat list (unsorted)
        ...
```

**Key constraints:**

- `ParserRouter` ONLY knows about **abstract** Parser classes — never about concrete implementations
- Resolution from abstract → concrete happens via a **registry** (dict or DI container), not hardcoded imports
- Extending to a new parser strategy requires zero changes to `ParserRouter`

## ParsedContentCollector

```python
class ParsedContentCollector:
    def collect(self, artifacts: list[ParsedArtifact], /) -> list[ParsedArtifact]:
        # 1. Sort by (source_path, line_span[0]) ascending
        # 2. Assign sequential `order` index (0-based) to each artifact
        # 3. Validate no gaps/overlaps in line spans — emit warning if overlap found
        #    (overlap: two artifacts from same source with intersecting line_spans)
        # 4. Return ordered, validated list
        ...
```

**Validation rules:**

| Condition | Action |
|-----------|--------|
| Overlapping line spans (same source) | `logger.warning("Overlap: ...")` — keep both, mark with warning |
| Gap between blocks | Acceptable (whitespace, non-parsed content) — no error |
| Out-of-order input | Sorted by collector; not an error |

## Pipeline Stage

```python
class _ParseAndCollectStage(Stage):
    # ┌─────────────────────────────────────────────────────┐
    # │ 1. ParserRouter.route(items) -> flat list           │
    # │ 2. Each Parser returns ParsedArtifact list          │
    # │ 3. ParsedContentCollector.collect() -> sort+validate│
    # │ 4. Result: ordered list of structured blocks        │
    # └─────────────────────────────────────────────────────┘
```

Router + Collector contain **zero parsing logic**. They are pure orchestration.

## Extension Flow

1. Author writes `class MyNewParser(BaseParserABC)` implementing `parse()`
2. Registers it in the parser config/registry against the appropriate abstract class
3. Router picks it up automatically — no router code changes
4. Collector remains unchanged — it only sees `ParsedArtifact` instances
