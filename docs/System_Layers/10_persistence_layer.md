# Persistence Layer

All persistence goes through **adapters** - zero coupling to any provider.

## Base Adapter Interface

```python
class PersistenceAdapter(ABC):
    """Abstract base for all persistence adapters."""
    
    @abstractmethod
    def initialize(self, config: dict[str, Any]) -> None: ...
    
    @abstractmethod
    def save_registry(self, registry: FileSystemRegistry) -> None: ...
    
    @abstractmethod
    def load_registry(self) -> FileSystemRegistry: ...
    
    @abstractmethod
    def save_node(self, node: FileSystemNode) -> None: ...
    
    @abstractmethod
    def load_node(self, node_id: UUID) -> FileSystemNode: ...
    
    @abstractmethod
    def delete_node(self, node_id: UUID) -> None: ...
    
    @abstractmethod
    def save_layer(self, layer: Layer) -> None: ...
    
    @abstractmethod
    def load_layer(self, depth: int) -> Layer: ...
    
    @abstractmethod
    def save_context(self, context: Context) -> None: ...
    
    @abstractmethod
    def load_context(self, context_id: UUID) -> Context: ...
    
    @abstractmethod
    def save_embedding(self, embedding: Embedding) -> None: ...
    
    @abstractmethod
    def load_embedding(self, embedding_id: UUID) -> Embedding: ...
    
    @abstractmethod
    def close(self) -> None: ...
```

## Graph Database Adapter

```python
class GraphDBAdapter(PersistenceAdapter):
    """
    Adapter for graph databases (Neo4j, Amazon Neptune, etc.)
    Ideal for: semantic relations, context graphs, path queries
    """
    
    # Nodes → Graph vertices with properties
    # Relations → Graph edges with weights/types
    # Contexts → Subgraphs with labels
    
    def find_connected_components(self) -> list[list[UUID]]:
        """Find disconnected clusters in the semantic graph."""
        ...
    
    def get_shortest_path(self, source_id: UUID, target_id: UUID) -> list[UUID]:
        """Shortest path in the semantic relation graph."""
        ...
    
    def get_centrality_scores(self) -> dict[UUID, float]:
        """Node centrality in the semantic graph."""
        ...
```

## Relational Database Adapter

```python
class RelationalDBAdapter(PersistenceAdapter):
    """
    Adapter for relational databases (PostgreSQL, SQLite, MySQL)
    Ideal for: structured queries, transactions, ACID compliance
    """
    
    # Schema:
    # - nodes (id, type, name, depth, parent_id, state, version, ...)
    # - content_nodes (node_id, size, extension, modified_time, ...)
    # - folder_nodes (node_id, file_children, folder_children, ...)
    # - layers (depth, name, file_count, folder_count, total_size, ...)
    # - layer_nodes (layer_depth, node_id)
    # - semantic_relations (id, type, source_id, target_id, direction, confidence, ...)
    # - contexts (id, name, scope, description, ...)
    # - context_participants (context_id, node_id)
    # - context_relations (context_id, relation_id)
    # - embeddings (id, source_file_id, vector, model, dimensions, ...)
    # - contents (file_id, encoding, file_type, content_hash, content_size, ...)
    
    def query_nodes_by_type(self, extension: str) -> list[FileSystemNode]: ...
    def query_nodes_by_state(self, state: NodeState) -> list[FileSystemNode]: ...
    def query_nodes_by_depth_range(self, min_depth: int, max_depth: int) -> list[FileSystemNode]: ...
    def transaction(self) -> ContextManager: ...
```

## NoSQL / Document Database Adapter

```python
class NoSQLAdapter(PersistenceAdapter):
    """
    Adapter for document databases (MongoDB, DynamoDB, CouchDB)
    Ideal for: flexible schemas, hierarchical storage, fast reads
    """
    
    # Each node stored as a document with embedded children/references
    # Layer documents with embedded node references
    # Context documents with embedded participant/relation lists
    
    def aggregate_layer_stats(self) -> list[dict[str, Any]]: ...
    def search_by_metadata(self, key: str, value: Any) -> list[FileSystemNode]: ...
    def full_text_search(self, query: str) -> list[UUID]: ...
```

## Disk Files Adapter (First Version)

```python
class DiskFileAdapter(PersistenceAdapter):
    """
    Adapter for flat file storage on disk.
    First version persistence - no external dependencies.
    """
    
    # Storage layout:
    # .gitnexus_fs/
    # ├── registry.json          # FileSystemRegistry metadata
    # ├── starting_point.json    # StartingPointNode
    # ├── nodes/
    # │   ├── {uuid}.json        # Individual node files
    # │   ├── files/             # ContentNode files
    # │   └── folders/           # FolderNode files
    # ├── layers/
    # │   ├── {depth}.json       # Layer files by depth
    # ├── relations/
    # │   ├── {uuid}.json        # Semantic relation files
    # ├── contexts/
    # │   ├── {uuid}.json        # Context files
    # └── embeddings/
    #     ├── {uuid}.json        # Embedding metadata
    #     └── vectors/           # Binary vector files (.npy or similar - format TBD)
    
    def __init__(self, base_path: str): ...
    
    def _serialize_node(self, node: FileSystemNode) -> dict: ...
    def _deserialize_node(self, data: dict) -> FileSystemNode: ...
    
    def batch_save(self, nodes: list[FileSystemNode]) -> None:
        """Optimized bulk save."""
        ...
    
    def compact(self) -> None:
        """Clean up deleted nodes, merge small files."""
        ...
    
    def export(self, format: str = "json") -> str:
        """Export entire registry to a single file (JSON, YAML, etc)."""
        ...
    
    def import_from(self, path: str) -> FileSystemRegistry:
        """Import registry from exported file."""
        ...
```
