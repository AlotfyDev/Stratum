# Loader + Pipeline — Design Spec

## Loader

```python
class Loader(ABC):
    @abstractmethod
    def load(self, source: Any, /) -> list[dict]:
        # Returns items, each with keys:
        #   "path": str       — relative/absolute path
        #   "ext": str        — file extension (".py", ".md", ...)
        #   "content": str    — file text content
        #   "raw": bytes      — raw bytes (optional, for binary parsers)
        ...
```

### Concrete Loaders

**`DiskFileLoader(Loader)`** — single class, no sub-classes (loading logic doesn't vary by file type)

```python
class DiskFileLoader(Loader):
    def __init__(self, exclude_dirs: frozenset[str] | None = None,
                 exclude_exts: frozenset[str] | None = None,
                 include_exts: frozenset[str] | None = None,
                 follow_symlinks: bool = False):
        ...

    def load(self, source_dir: str, /) -> list[dict]:
        # walks directory, reads files, returns {path, ext, content}
        ...
```

**`DirectoryLoader(Loader)`** — adds relative path metadata

```python
class DirectoryLoader(DiskFileLoader):
    def load(self, source_dir: str, /) -> list[dict]:
        # same as DiskFileLoader but 'path' keys are relative to source_dir
        ...
```

**`TaxonomyLoader(Loader)`**

```python
class TaxonomyLoader(Loader):
    def __init__(self, build_fn: Callable | None = None,
                 node_types: frozenset[str] | None = None):
        # node_types=None -> load all types
        # node_types={"class"} -> filter by node type
        ...

    def load(self, graph: "TaxonomyGraph", /) -> list[dict]:
        # Reads nodes + relationships from TaxonomyGraph
        # Builds content from node properties/descriptions
        # Returns items with path="taxonomy://<type>/<name>"
        ...
```

## Pipeline ABCs

```python
class ProcessingUnit(ABC):
    @abstractmethod
    def process(self, context: dict, /) -> dict:
        # Immutable input; returns mutated copy of context
        ...

class Stage(ABC):
    name: str
    units: list[ProcessingUnit]

    @abstractmethod
    def execute(self, context: dict) -> dict:
        # Runs each unit sequentially, passing context through
        ...

class Pipeline(ABC):
    stages: list[Stage]

    @abstractmethod
    def run(self, input_data: Any) -> dict:
        # Executes stages sequentially
        ...
```

## IngestionPipeline

```python
class IngestionPipeline(Pipeline):
    stages: list[Stage] = [
        # [Loader] optionally prepended if loader is provided
        LoaderStage,           # DiskFileLoader / DirectoryLoader / TaxonomyLoader
        ParseAndCollectStage,  # ParserRouter + ParsedContentCollector
        EmbedStage,            # EmbeddingAdapter
        GraphStorageStage,     # GraphDBAdapter (Kuzu)
        VectorIndexStage,      # VectorIndexAdapter (Faiss)
    ]

    def __init__(self, loader: Loader | None = None, ...):
        # If loader provided, prepend LoaderStage
        ...

    def run(self, items: list[dict] | None = None,
            source: str | None = None) -> dict:
        # Mutually exclusive: provide items directly or source for loader
        ...
```

## SemanticPipeline

```python
class SemanticPipeline(Pipeline):
    stages: list[Stage] = [
        QueryEmbedStage,   # EmbeddingAdapter.embed_query
        VectorSearchStage, # VectorIndexAdapter.search
        GraphRetrievalStage, # GraphDBAdapter.execute (cypher query)
    ]

    def run(self, query: str, k: int = 5) -> dict:
        # Returns: {query_vector, results: [(node_id, score, metadata)]}
        ...
```

## Taxonomy Ingestion (`taxonomy_ingestion.py`)

Rich metadata model where enum values become first-class Kuzu nodes:

- `NodeType`, `DomainType`, `RelationType`, `Status` → Kuzu node tables
- Classification rels: `has_node_type`, `has_domain`, `has_status`
- All 16 `RelationType` values → Kuzu rel tables (full edge set)
- Parallel FAISS index built alongside Kuzu nodes

```python
class TaxonomyIngestion:
    def __init__(self, graph_adapter: KuzuGraphAdapter,
                 embed_adapter: ONNXEmbeddingAdapter,
                 vector_adapter: FaissVectorIndexAdapter):
        ...

    def ingest(self, graph: TaxonomyGraph) -> dict:
        # 1. Create enum nodes (NodeType, DomainType, RelationType, Status)
        # 2. Create content nodes with embeddings
        # 3. Create classification rels
        # 4. Create all 16 RelationType rels
        # 5. Build/update FAISS index
        # Returns: {nodes_created, rels_created, index_size}
        ...
```

## Context Flow Through Pipeline

```python
# Context dict evolves through stages:
{
    "source": ...,              # original source path/query
    "items": [...],             # Loader output
    "artifacts": [...],         # ParseAndCollectStage output
    "embeddings": np.ndarray,   # EmbedStage output
    "graph_nodes": [...],       # GraphStorageStage output
    "vector_index": ...,        # VectorIndexStage output
}
```
