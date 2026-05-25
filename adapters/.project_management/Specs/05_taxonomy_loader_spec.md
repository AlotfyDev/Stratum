# Taxonomy Loader — Design Spec

## Scope

This spec covers Stage 1 of `TaxonomyIngestionPipeline`: `TaxonomyLoadStage` and its single processing unit `_TaxonomyLoadUnit`.

## TaxonomyLoader Enhancement

### Current Item Schema

The existing `TaxonomyLoader.load()` returns items with taxonomy fields buried inside a nested `"properties"` dict:

```python
{
    "id": int,           # sha256 → int64 hash
    "text": str,         # f"{node.name}: {node.description}"
    "label": str,        # node.domain.value
    "properties": {
        "node_type": str,
        "domain": str,
        "status": str,
        "source_file": str,
    }
}
```

### Enhanced Item Schema

Promote all taxonomy fields to top-level keys so later stages can access them directly (no need to dig into `"properties"`):

```python
{
    "id": int,                  # sequential INT64 (assigned in NodeInsertUnit)
    "uuid": str,                # node.id as string (original UUID)
    "name": str,                # node.name
    "description": str,         # node.description
    "text": str,                # f"{node.name}: {node.description}" (for embedding)
    "label": str,               # node.domain.value
    "source_file": str,         # node.source_file
    "node_type": str,           # node.node_type.value
    "domain": str,              # node.domain.value
    "status": str,              # node.status.value
    "properties": {},           # kept for backward compat
}
```

### Loader Signature (unchanged)

```python
class TaxonomyLoader(Loader):
    def __init__(
        self,
        build_fn: Callable[[], TaxonomyGraph] | None = None,
        node_types: frozenset[str] | None = None,
    ) -> None: ...

    def load(self, source: Any = None, /) -> list[dict]: ...
```

**Resolution order:**
1. If `source` is a `TaxonomyGraph`, use it directly.
2. If `build_fn` is provided, call `build_fn()` to get graph.
3. If neither, use empty `TaxonomyGraph()`.
4. If `node_types` is set, filter returned items to only those matching types.

## _TaxonomyLoadUnit

```python
class _TaxonomyLoadUnit(ProcessingUnit):
    def __init__(self, loader: TaxonomyLoader) -> None:
        self._loader = loader

    def process(self, context: dict, /) -> dict:
        source = context.get("source")
        graph = source if isinstance(source, TaxonomyGraph) else None
        if graph is None and self._loader._build_fn:
            graph = self._loader._build_fn()
        if graph is None:
            graph = TaxonomyGraph()
        context["items"] = self._loader.load(source)
        context["taxonomy_graph"] = graph
        return context
```

**Why store `taxonomy_graph` in context:** `TaxonomyLoader.load()` returns flat item dicts but drops edges and enum metadata. Stage 3 needs the full `TaxonomyGraph` to:
1. Know which enum values to populate
2. Know which edges to insert
3. Know the UUID→int mapping

## _TaxonomyLoadStage

```python
class _TaxonomyLoadStage(Stage):
    def __init__(self, loader: TaxonomyLoader) -> None:
        super().__init__("taxonomy_load", [_TaxonomyLoadUnit(loader)])

    def execute(self, context: dict, /) -> dict:
        for unit in self.units:
            context = unit.process(context)
        return context
```

## Edge Cases

### Empty TaxonomyGraph
- `graph.nodes == {}`, `graph.edges == []`
- `loader.load()` returns empty list → `context["items"] = []`
- `context["taxonomy_graph"]` is an empty `TaxonomyGraph` instance
- Later stages handle empty items gracefully (no nodes to embed, insert, or index)

### node_types Filtering

`TaxonomyLoader.__init__` accepts `node_types: frozenset[str] | None`. When set:
- Only matching nodes appear in `context["items"]`
- The FULL `TaxonomyGraph` is stored in `context["taxonomy_graph"]` (not filtered)
- This ensures Stage 3 can still access all enum values and edges (edges may reference filtered-out nodes)
- Edge insert unit silently skips edges whose source or target is missing from `uuid_to_int`

### Duplicate Node UUIDs
- Nodes are keyed by Kuzu `PRIMARY KEY (id)`. Sequential assignment means no duplicates if graph is well-formed
- The `uuid_to_int` mapping produces unique ints — if the same UUID appears twice, its first mapping wins
- This is a `TaxonomyGraph` builder bug, not handled here

### Build Function Failure
- If `build_fn` raises, the exception propagates through `_TaxonomyLoadUnit.process()`
- No recovery — caller must catch and retry
