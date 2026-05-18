# File System Layered Graph - Architecture Specification

## 1. Overview

A Python-based file system analyzer that builds a layered graph representation of directory structures using Pydantic data structures for validation, serialization, and cross-platform compatibility.

Architecture Pattern: **Flat Registry + Pointers/References/IDs**

## 2. Core Concepts

### 2.1 Layer (كيان مستقل)
Each depth level in the file system is represented as an independent `Layer` entity containing:
- Depth index
- File/folder counts
- Total size metrics
- Node references (IDs)
- Extensible insights dictionary
- Version & state tracking

### 2.2 StartingPoint (نقطة البداية)
A specialized folder entity that serves as:
- The anchor for all relative path calculations
- Depth = 0 reference point
- The root of the scan operation
- Inherits from `FolderNode` with special semantics

### 2.3 Node Types
- **FileNode**: Represents a file with metadata (size, extension, timestamps)
- **FolderNode**: Represents a directory with child references
- **StartingPointNode**: Specialized folder, basis for relative path computation

### 2.4 Navigation Structure
Every node maintains:
- `parent_id` → Single parent reference (forms parent chain / linked list)
- `children_ids` → Direct children
- `sibling_ids` → Same-depth siblings under same parent

### 2.5 Version & State Tracking
Every entity (FileNode, FolderNode, Layer, StartingPointNode) carries:
- `version: int` - Incremented on each mutation
- `state: NodeState` - Lifecycle state enum
- `last_modified: datetime` - Track when state/version changed

## 3. Data Structures

### 3.1 Enums

```python
class NodeState(str, Enum):
    CREATED = "created"
    RECENTLY_UPDATED = "recently_updated"
    RENAMED = "renamed"
    DELETED = "deleted"
    MOVED = "moved"
    UNCHANGED = "unchanged"

class OSPlatform(str, Enum):
    WINDOWS = "windows"
    POSIX = "posix"
    MACOS = "macos"
```

### 3.2 VersionedMixin

```python
class VersionedMixin(BaseModel):
    version: int = 1
    state: NodeState = NodeState.CREATED
    last_modified: datetime = Field(default_factory=datetime.now)
    
    def bump_version(self, reason: str = "") -> None:
        """Increment version and update timestamp."""
        self.version += 1
        self.last_modified = datetime.now()
        
    def mark_state(self, state: NodeState) -> None:
        """Transition to a new state."""
        self.state = state
        self.bump_version()
```

### 3.3 Layer (كيان مستقل)

```python
class Layer(VersionedMixin):
    depth: int
    name: str
    file_count: int = 0
    folder_count: int = 0
    total_size: int = 0
    node_ids: list[UUID] = []
    insights: dict[str, Any] = {}
    
    def compute_stats(self, registry: "FileSystemRegistry") -> dict[str, Any]: ...
    def add_insight(self, key: str, value: Any) -> None: ...
    def add_node(self, node_id: UUID) -> None: ...
    def remove_node(self, node_id: UUID) -> None: ...
```

### 3.3 Semantic Relations (Composable Component)

Each node composes a `SemanticRelations` sub-component that tracks non-hierarchical relationships.

```python
class SemanticRelationType(str, Enum):
    DEPENDS_ON = "depends_on"         # File A depends on File B
    REFERENCES = "references"         # File A references File B
    IMPORTS = "imports"               # Module imports
    CONTAINS_SEMANTIC = "contains_semantic"  # Folder contains files with semantic grouping
    SIMILAR_TO = "similar_to"         # Content/type similarity
    PRECEDES = "precedes"             # Execution/processing order
    GROUPED_WITH = "grouped_with"     # User-defined grouping
    CUSTOM = "custom"                 # Extensible custom relation

class RelationDirection(str, Enum):
    OUTBOUND = "outbound"  # This node → target
    INBOUND = "inbound"    # Target → this node
    BIDIRECTIONAL = "bidirectional"

class SemanticRelation(VersionedMixin):
    id: UUID = Field(default_factory=uuid4)
    relation_type: SemanticRelationType
    source_id: UUID
    target_id: UUID
    direction: RelationDirection = RelationDirection.OUTBOUND
    confidence: float = 1.0              # 0.0-1.0 for inferred relations
    description: str = ""
    tags: list[str] = []                 # User-defined tags for filtering
    metadata: dict[str, Any] = {}        # Extensible payload
    
    def reverse(self) -> "SemanticRelation":
        """Return a relation with swapped source/target."""
        ...

class NodeSemanticRegistry(BaseModel):
    """Per-node registry of semantic relations."""
    node_id: UUID
    outbound: dict[UUID, SemanticRelation] = {}   # relations FROM this node
    inbound: dict[UUID, SemanticRelation] = {}    # relations TO this node
    
    def add_relation(self, relation: SemanticRelation) -> None: ...
    def remove_relation(self, relation_id: UUID) -> None: ...
    def get_relations_of_type(self, rel_type: SemanticRelationType) -> list[SemanticRelation]: ...
    def get_related_nodes(self) -> list[UUID]: ...
    def count(self) -> int: ...
```

### 3.4 FileSystemNode (Base)

```python
class FileSystemNode(VersionedMixin):
    id: UUID = Field(default_factory=uuid4)
    name: str
    absolute_path: str
    depth: int
    parent_id: Optional[UUID] = None
    children_ids: list[UUID] = []
    sibling_ids: list[UUID] = []
    
    # Composed semantic relations component
    semantic_relations: NodeSemanticRegistry = Field(default_factory=NodeSemanticRegistry)
    
    def get_relative_path(self, starting_point: "StartingPointNode") -> PurePath: ...
    def relative_to(self, other: "FileSystemNode", starting_point: "StartingPointNode") -> PurePath: ...
    def cross_platform_path(self, platform: OSPlatform) -> str: ...
    def get_parent_chain(self, registry: "FileSystemRegistry") -> list["FileSystemNode"]: ...
    def compute_relative_between(self, target: "FileSystemNode", registry: "FileSystemRegistry") -> PurePath: ...
```

### 3.5 Content (Composed Component for FileNode)

Every `FileNode` composes a `Content` sub-component that manages the actual file data.

```python
class ContentEncoding(str, Enum):
    UTF8 = "utf-8"
    ASCII = "ascii"
    LATIN1 = "latin-1"
    BINARY = "binary"
    BASE64 = "base64"

class FileType(str, Enum):
    TEXT = "text"
    CODE = "code"
    BINARY = "binary"
    MARKUP = "markup"
    DATA = "data"
    UNKNOWN = "unknown"

class Content(VersionedMixin):
    """
    Composed sub-component of FileNode that manages file content.
    Separated from FileNode to allow lazy loading and independent caching.
    """
    file_id: UUID
    raw_data: Optional[bytes] = None           # Lazy-loaded on demand
    text_content: Optional[str] = None         # Decoded text (for text/code files)
    encoding: ContentEncoding = ContentEncoding.UTF8
    file_type: FileType = FileType.UNKNOWN
    content_hash: str = ""                     # SHA256 for dedup/change detection
    content_size: int = 0                      # Size in bytes
    line_count: int = 0                        # For text/code files
    mime_type: Optional[str] = None
    last_content_read: Optional[datetime] = None
    
    # Embedding reference (links to Embedding model)
    embedding_id: Optional[UUID] = None
    
    def load_from_path(self, path: str) -> None: ...
    def compute_hash(self) -> str: ...
    def detect_type(self) -> FileType: ...
    def detect_encoding(self) -> ContentEncoding: ...
    def get_text_preview(self, lines: int = 10) -> str: ...
    def is_binary(self) -> bool: ...
```

### 3.5.1 FileNode (Updated)

```python
class FileNode(FileSystemNode):
    size: int = 0
    extension: str = ""
    modified_time: Optional[datetime] = None
    created_time: Optional[datetime] = None
    accessed_time: Optional[datetime] = None
    
    # Composed content component (lazy-loaded)
    content: Optional[Content] = None
```

### 3.6 FolderNode

```python
class FolderNode(FileSystemNode):
    file_children: list[UUID] = []
    folder_children: list[UUID] = []
    
    def add_file_child(self, file_id: UUID) -> None: ...
    def add_folder_child(self, folder_id: UUID) -> None: ...
    def remove_child(self, child_id: UUID) -> None: ...
```

### 3.7 StartingPointNode

```python
class StartingPointNode(FolderNode):
    """
    Specialized folder node that anchors all relative path calculations.
    This is the user-defined root/starting point of the scan.
    Depth is always 0 for this node.
    """
    depth: int = Field(default=0, frozen=True)
    state: NodeState = Field(default=NodeState.RECENTLY_UPDATED, frozen=False)
    original_name: Optional[str] = None  # Track if renamed
    
    def normalize_path(self) -> PurePath:
        """Normalize the absolute path for consistent relative computation."""
        ...
        
    def resolve_relative(self, absolute_path: str, platform: OSPlatform = OSPlatform.WINDOWS) -> PurePath:
        """
        Compute relative path from any absolute path.
        This is the fundamental operation of the system.
        """
        ...
```

### 3.8 FileSystemRegistry (Flat Registry + Pointers)

```python
class FileSystemRegistry(BaseModel):
    nodes: dict[UUID, FileSystemNode] = {}
    layers: dict[int, Layer] = {}
    starting_point: StartingPointNode
    file_nodes: dict[UUID, FileNode] = {}
    folder_nodes: dict[UUID, FolderNode] = {}
    
    # System-owned registries
    semantic_relations: SemanticRelationRegistry = Field(default_factory=SemanticRelationRegistry)
    contexts: ContextRegistry = Field(default_factory=ContextRegistry)
    
    def add_node(self, node: FileSystemNode) -> None:
        """Add node to registry, update parent/layer references."""
        self.nodes[node.id] = node
        if isinstance(node, FileNode):
            self.file_nodes[node.id] = node
        elif isinstance(node, FolderNode):
            self.folder_nodes[node.id] = node
        self._update_layer(node)
        
    def get_node(self, node_id: UUID) -> FileSystemNode: ...
    def get_layer(self, depth: int) -> Layer: ...
    def get_nodes_at_depth(self, depth: int) -> list[FileSystemNode]: ...
    
    def compute_relative_between(self, source_id: UUID, target_id: UUID) -> PurePath:
        """
        Compute relative path between ANY two nodes.
        Uses absolute paths as ground truth.
        """
        source = self.get_node(source_id)
        target = self.get_node(target_id)
        return target.absolute_path.relative_to(source.absolute_path)
    
    def compute_relative_from_starting_point(self, node_id: UUID) -> PurePath:
        """Compute relative path from starting point to node."""
        node = self.get_node(node_id)
        return node.absolute_path.relative_to(self.starting_point.absolute_path)
    
    def get_insights(self) -> dict[str, Any]:
        """Aggregate insights from all layers and nodes."""
        ...
    
    def mark_deleted(self, node_id: UUID) -> None:
        """Soft-delete: mark node state as DELETED, bump version."""
        node = self.get_node(node_id)
        node.mark_state(NodeState.DELETED)
        
    def mark_renamed(self, node_id: UUID, new_name: str) -> None:
        """Mark node as renamed, update name, bump version."""
        node = self.get_node(node_id)
        node.name = new_name
        node.mark_state(NodeState.RENAMED)
    
    def _update_layer(self, node: FileSystemNode) -> None:
        """Add node to appropriate layer, update layer stats."""
        layer = self.layers.get(node.depth) or Layer(depth=node.depth, name=f"Layer-{node.depth}")
        layer.add_node(node.id)
        self.layers[node.depth] = layer
```

### 3.9 Context (كيان مستقل)

A `Context` groups nodes and their semantic relations under a named scope. The system owns all context instances via `ContextRegistry`.

```python
class ContextScope(str, Enum):
    USER_DEFINED = "user_defined"       # Manually created by user
    AUTO_DISCOVERED = "auto_discovered" # Inferred by system (e.g., dependency clusters)
    PROJECT = "project"                 # Project-scoped context
    FEATURE = "feature"                 # Feature-scoped context
    TEMPORARY = "temporary"             # Session-based, non-persisted

class Context(VersionedMixin):
    id: UUID = Field(default_factory=uuid4)
    name: str
    description: str = ""
    scope: ContextScope = ContextScope.USER_DEFINED
    participants: list[UUID] = []              # Node IDs participating in this context
    semantic_relations: list[UUID] = []        # Relation IDs relevant to this context
    tags: list[str] = []                       # User-defined tags for filtering
    metadata: dict[str, Any] = {}              # Extensible payload
    
    def add_participant(self, node_id: UUID) -> None: ...
    def remove_participant(self, node_id: UUID) -> None: ...
    def add_relation(self, relation_id: UUID) -> None: ...
    def remove_relation(self, relation_id: UUID) -> None: ...
    def get_participant_nodes(self, registry: FileSystemRegistry) -> list[FileSystemNode]: ...
    def get_relations(self, semantic_registry: "SemanticRelationRegistry") -> list[SemanticRelation]: ...
```

### 3.10 ContextRegistry (System-Owned)

```python
class ContextRegistry(BaseModel):
    """
    System-owned registry for all Context instances.
    The FileSystemRegistry holds a reference to this registry.
    """
    contexts: dict[UUID, Context] = {}
    name_index: dict[str, UUID] = {}  # Quick lookup by name
    
    def create_context(self, name: str, description: str = "", scope: ContextScope = ContextScope.USER_DEFINED) -> Context: ...
    def get_context(self, context_id: UUID) -> Context: ...
    def get_context_by_name(self, name: str) -> Optional[Context]: ...
    def delete_context(self, context_id: UUID) -> None: ...
    
    def add_participant(self, context_id: UUID, node_id: UUID) -> None: ...
    def remove_participant(self, context_id: UUID, node_id: UUID) -> None: ...
    def add_relation_to_context(self, context_id: UUID, relation_id: UUID) -> None: ...
    
    def get_contexts_for_node(self, node_id: UUID) -> list[Context]:
        """Find all contexts that include this node."""
        ...
    
    def get_contexts_for_relation(self, relation_id: UUID) -> list[Context]:
        """Find all contexts that include this relation."""
        ...
    
    def find_overlap(self, context_a_id: UUID, context_b_id: UUID) -> dict[str, list[UUID]]:
        """Find shared participants and relations between two contexts."""
        ...
```

### 3.11 SemanticRelationRegistry (Global)

```python
class SemanticRelationRegistry(BaseModel):
    """
    Global registry for all semantic relations across all nodes.
    Enables cross-node queries, graph traversal, and context-aware filtering.
    """
    relations: dict[UUID, SemanticRelation] = {}
    type_index: dict[SemanticRelationType, list[UUID]] = {}   # Relations by type
    source_index: dict[UUID, list[UUID]] = {}                 # Relations by source node
    target_index: dict[UUID, list[UUID]] = {}                 # Relations by target node
    
    def add_relation(self, relation: SemanticRelation) -> None: ...
    def remove_relation(self, relation_id: UUID) -> None: ...
    def get_relation(self, relation_id: UUID) -> SemanticRelation: ...
    
    def get_relations_by_type(self, rel_type: SemanticRelationType) -> list[SemanticRelation]: ...
    def get_relations_from_node(self, source_id: UUID) -> list[SemanticRelation]: ...
    def get_relations_to_node(self, target_id: UUID) -> list[SemanticRelation]: ...
    
    def get_connected_nodes(self, node_id: UUID) -> list[UUID]:
        """All nodes connected to this node (inbound + outbound)."""
        ...
    
    def find_path(self, source_id: UUID, target_id: UUID, max_depth: int = 10) -> list[UUID]:
        """BFS/DFS to find semantic path between two nodes."""
        ...
    
    def get_subgraph(self, context: Context) -> list[SemanticRelation]:
        """Extract relations that belong to a specific context."""
        ...
```

### 3.12 Embeddings Model (Semantic Similarity)

Vector embeddings for content similarity search.

```python
class EmbeddingModel(str, Enum):
    TEXT_EMBEDDING_3_SMALL = "text-embedding-3-small"
    TEXT_EMBEDDING_3_LARGE = "text-embedding-3-large"
    ALL_MINILM_L6_V2 = "all-MiniLM-L6-v2"
    CUSTOM = "custom"

class SimilarityMetric(str, Enum):
    COSINE = "cosine"
    EUCLIDEAN = "euclidean"
    DOT_PRODUCT = "dot_product"
    MANHATTAN = "manhattan"

class Embedding(VersionedMixin):
    """
    Represents a vector embedding for a file's content.
    Used for semantic similarity search between files.
    """
    id: UUID = Field(default_factory=uuid4)
    source_file_id: UUID                      # Links to FileNode.content
    vector: list[float]                        # The embedding vector
    model: EmbeddingModel
    dimensions: int                            # Vector dimensionality (e.g., 384, 1536, 3072)
    similarity_metric: SimilarityMetric = SimilarityMetric.COSINE
    content_hash: str                          # For cache invalidation
    created_at: datetime = Field(default_factory=datetime.now)
    
    class Config:
        # Pydantic v2: allow numpy arrays or large lists
        arbitrary_types_allowed = True

class EmbeddingRegistry(BaseModel):
    """
    Registry for all embeddings. Supports similarity queries.
    """
    embeddings: dict[UUID, Embedding] = {}
    file_id_index: dict[UUID, UUID] = {}       # file_id → embedding_id
    
    def add_embedding(self, embedding: Embedding) -> None: ...
    def get_embedding(self, embedding_id: UUID) -> Embedding: ...
    def get_embedding_for_file(self, file_id: UUID) -> Optional[Embedding]: ...
    
    def find_similar(self, target_embedding_id: UUID, threshold: float = 0.8, limit: int = 10) -> list[tuple[UUID, float]]:
        """Find embeddings similar to target, return (id, similarity_score)."""
        ...
    
    def find_similar_by_vector(self, vector: list[float], threshold: float = 0.8, limit: int = 10) -> list[tuple[UUID, float]]:
        """Find embeddings similar to a raw vector."""
        ...
    
    def compute_similarity(self, id_a: UUID, id_b: UUID) -> float: ...
    
    def bulk_similarity(self, embedding_ids: list[UUID]) -> dict[tuple[UUID, UUID], float]:
        """Compute pairwise similarity for a set of embeddings (optimized batch)."""
        ...
```

### 3.13 Content vs Context - Distinction

**Content** = File data (raw bytes, text, encoding, hash) → managed by `Content` entity
**Context** = Semantic grouping (participants, relations, scope) → managed by `Context` entity

These are completely separate concepts:
- Content is about **what** a file contains
- Context is about **why** files are grouped together semantically

## 4. Persistence Layer (Adapter Pattern)

All persistence goes through **adapters** - zero coupling to any provider.

### 4.1 Base Adapter Interface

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

### 4.2 Graph Database Adapter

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

### 4.3 Relational Database Adapter

```python
class RelationalDBAdapter(PersistenceAdapter):
    """
    Adapter for relational databases (PostgreSQL, SQLite, MySQL)
    Ideal for: structured queries, transactions, ACID compliance
    """
    
    # Schema:
    # - nodes (id, type, name, absolute_path, depth, parent_id, state, version, ...)
    # - file_nodes (node_id, size, extension, modified_time, ...)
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

### 4.4 NoSQL / Document Database Adapter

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

### 4.5 Disk Files Adapter (First Version)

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
    # │   ├── files/             # FileNode files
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

## 5. Cache/Memory Layer (Adapter Pattern)

All caching goes through **adapters** - zero coupling to any provider.

### 5.1 Base Cache Adapter

```python
class CacheAdapter(ABC):
    """Abstract base for all cache adapters."""
    
    @abstractmethod
    def get(self, key: str) -> Optional[Any]: ...
    
    @abstractmethod
    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> None: ...
    
    @abstractmethod
    def delete(self, key: str) -> None: ...
    
    @abstractmethod
    def exists(self, key: str) -> bool: ...
    
    @abstractmethod
    def clear(self) -> None: ...
    
    @abstractmethod
    def get_stats(self) -> dict[str, Any]: ...
```

### 5.2 Cache Strategies for Embeddings

**Option 1: In-Memory LRU Cache**
- `functools.lru_cache` or custom LRU
- Fast, but memory-bound
- Best for: small codebases (<10k files)
- TTL: None (embeddings don't expire until content changes)

**Option 2: Tiered Cache (RAM → Disk → DB)**
- L1: In-memory dict (hot embeddings)
- L2: Local disk cache (pickle/joblib serialized vectors)
- L3: Database (persistent storage)
- Best for: medium-large codebases

**Option 3: Embedding-Specific Cache**
- Keyed by `content_hash` (not file path)
- Auto-invalidation when content changes
- Pre-computed similarity matrix for frequently accessed embeddings

### 5.3 Embedding Cache Adapter

```python
class EmbeddingCacheAdapter(CacheAdapter):
    """
    Specialized cache for embeddings with encode/decode operations.
    """
    
    def get_embedding(self, file_id: UUID) -> Optional[Embedding]: ...
    def cache_embedding(self, file_id: UUID, embedding: Embedding, ttl: int = 0) -> None: ...
    
    def encode(self, content: str, model: EmbeddingModel) -> list[float]:
        """
        Encode text content to vector.
        Caches result by content_hash to avoid recomputation.
        """
        content_hash = hashlib.sha256(content.encode()).hexdigest()
        cache_key = f"embedding:{model.value}:{content_hash}"
        
        cached = self.get(cache_key)
        if cached:
            return cached
        
        vector = self._encoder.encode(content, model=model)
        self.set(cache_key, vector)
        return vector
    
    def decode(self, embedding_id: UUID) -> Optional[str]:
        """
        Reverse operation: find the original content that produced this embedding.
        Only possible if content is cached.
        """
        cache_key = f"content:{embedding_id}"
        return self.get(cache_key)
    
    def invalidate_by_hash(self, content_hash: str) -> None:
        """Invalidate cached embedding when content changes."""
        ...
    
    def get_cache_key(self, content_hash: str, model: EmbeddingModel) -> str:
        """Generate consistent cache key."""
        return f"emb:{model.value}:{content_hash}"
```

### 5.4 Node Cache Adapter

```python
class NodeCacheAdapter(CacheAdapter):
    """
    Cache for FileSystemNode objects.
    Supports lazy loading and state-aware caching.
    """
    
    def get_node(self, node_id: UUID) -> Optional[FileSystemNode]: ...
    def cache_node(self, node: FileSystemNode, ttl: int = 3600) -> None: ...
    
    def invalidate_node(self, node_id: UUID) -> None: ...
    def invalidate_by_state(self, state: NodeState) -> None: ...
    
    def get_parent_chain(self, node_id: UUID) -> list[FileSystemNode]:
        """Cached parent chain traversal."""
        ...
    
    def prefetch_layer(self, depth: int) -> None:
        """Prefetch all nodes at a given depth."""
        ...
```

### 5.5 Graph Cache Adapter

```python
class GraphCacheAdapter(CacheAdapter):
    """
    Specialized cache for graph traversal results.
    Caches expensive computations: shortest paths, connected components, centrality.
    """
    
    def get_shortest_path(self, source_id: UUID, target_id: UUID) -> Optional[list[UUID]]: ...
    def cache_shortest_path(self, source_id: UUID, target_id: UUID, path: list[UUID], ttl: int = 0) -> None: ...
    
    def get_connected_components(self) -> Optional[list[list[UUID]]]: ...
    def cache_connected_components(self, components: list[list[UUID]], ttl: int = 0) -> None: ...
    
    def get_centrality_scores(self) -> Optional[dict[UUID, float]]: ...
    def cache_centrality_scores(self, scores: dict[UUID, float], ttl: int = 0) -> None: ...
    
    def invalidate_graph_computation(self) -> None:
        """Invalidate all cached graph results (triggered by relation changes)."""
        ...
    
    def is_valid(self, relation_version: int) -> bool:
        """
        Check if cached graph results are still valid.
        Uses relation registry version to detect staleness.
        """
        ...
```

### 5.6 Cache Invalidation Strategy

```python
class CacheInvalidationPolicy(str, Enum):
    ON_WRITE = "on_write"           # Invalidate on any mutation
    TTL_BASED = "ttl_based"         # Time-to-live expiration
    LRU = "lru"                     # Least recently used eviction
    CONTENT_HASH = "content_hash"   # Invalidate when content hash changes
    VERSION_BASED = "version_based" # Invalidate when node.version changes
```

## 7. Cross-Platform Path Handling

- Store `absolute_path` as string (OS-native from scan)
- Convert to `PurePath` for computation
- `cross_platform_path(platform: OSPlatform)` renders for any target OS
- `PureWindowsPath` / `PurePosixPath` for conversion

## 8. Relative Path Computation

### Core Operations:
1. **From StartingPoint**: `node.relative_to(starting_point)`
2. **Between Any Two Nodes**: `node_a.compute_relative_between(node_b)`
3. **From Absolute Path**: `starting_point.resolve_relative(absolute_path)`

All operations use absolute paths as ground truth, computed via `pathlib.PurePath.relative_to()`.

## 9. Insights & Analytics

### Layer-based:
- Files/folders per layer
- Average folder depth
- Largest layers by size/count
- Depth distribution histogram

### Node-based:
- State distribution (created, updated, renamed, deleted)
- Version hotspots (frequently changed nodes)
- Orphan detection

### Global:
- Total nodes per type
- Tree balance metrics
- Path length statistics

### Context-based:
- Context size (participants count)
- Semantic relation density within context
- Cross-context semantic overlap (shared nodes/relations)
- Context clustering and grouping analysis

### Semantic Graph:
- Relation type distribution
- Graph connectivity metrics
- Orphan nodes (no semantic relations)
- Highly connected hubs (nodes with many relations)
- Semantic clusters (densely connected subgraphs)

### Content/Embedding-based:
- Embedding coverage (% of files with embeddings)
- Similarity distribution (average cosine similarity)
- Duplicate detection (identical content_hash)
- Semantic outlier files (dissimilar from neighbors)

## 10. Presentation Domain

The Presentation layer is a **thin, logic-free interface** that delegates all work to the business layer.

### 10.1 Architecture Principle

```
Presentation Layer (CLI/API/GUI)
        ↓
   Business Layer (FileSystemRegistry, Scanner, Insights)
        ↓
   Infrastructure Layer (Persistence Adapters, Cache Adapters)
```

**Rules:**
- Presentation layer **MUST NOT** contain business logic
- Presentation layer **ONLY** handles: input parsing, validation, formatting output, error display
- All business operations go through `FileSystemRegistry` and use cases
- Presentation layer is **pluggable** - we can add API or GUI later without touching business logic

### 10.2 CLI Interface

```python
class CLIPresenter:
    """
    Lightweight CLI wrapper around business logic.
    Uses dependency injection to access business services.
    """
    
    def __init__(self, registry: FileSystemRegistry, scanner: FileSystemScanner, insights: InsightsEngine): ...
    
    def scan(self, starting_point: str, max_depth: int | None = None, include_hidden: bool = False) -> int:
        """
        CLI command: scan a directory.
        Delegates to FileSystemScanner.scan().
        Returns exit code.
        """
        ...
    
    def show_layers(self, format: str = "table") -> int:
        """Display layer information in various formats."""
        ...
    
    def show_context(self, context_name: str, format: str = "json") -> int: ...
    
    def find_similar(self, file_path: str, threshold: float = 0.8) -> int: ...
    
    def export(self, output_path: str, format: str = "json") -> int:
        """Export registry to artifact format."""
        ...
    
    def show_graph_stats(self) -> int: ...
```

### 10.3 Input/Output Contracts

**Input Models** (Pydantic, used by CLI for validation only):
```python
class ScanCommandInput(BaseModel):
    starting_point: str = Field(..., description="Absolute path to scan root")
    max_depth: Optional[int] = None
    include_hidden: bool = False
    follow_symlinks: bool = False
    
class ExportCommandInput(BaseModel):
    output_path: str
    format: str = "json"
    include_embeddings: bool = False
```

**Output Models** (Pydantic, used to format output consistently):
```python
class ScanResultOutput(BaseModel):
    files_scanned: int
    folders_scanned: int
    layers_created: int
    duration_seconds: float
    errors: list[str] = []

class SimilarityResultOutput(BaseModel):
    source_file: str
    similar_files: list[tuple[str, float]]  # (path, similarity_score)
```

### 10.4 Error Handling in Presentation Layer

```python
class PresentationError(Exception):
    """Errors specific to presentation layer (formatting, display issues)."""
    pass

def handle_business_error(error: Exception) -> tuple[int, str]:
    """
    Map business/infrastructure errors to user-friendly CLI messages.
    Returns (exit_code, message).
    """
    if isinstance(error, FileNotFoundError):
        return (1, f"Starting point not found: {error.filename}")
    elif isinstance(error, PermissionError):
        return (1, f"Permission denied: {error.filename}")
    elif isinstance(error, CacheError):
        return (0, f"Warning: Cache operation failed, continuing without cache.")
    else:
        return (1, f"Unexpected error: {str(error)}")
```

## 11. Artifacts & Export Schemas

Artifacts are **read-only snapshots** of the system state, used for sharing, reporting, or visualization.

### 11.1 Export Formats

```python
class ExportFormat(str, Enum):
    JSON = "json"           # Full registry dump
    GRAPHML = "graphml"     # Graph visualization format (Neo4j, Gephi compatible)
    CSV = "csv"             # Flat tabular export
    MARKDOWN = "markdown"   # Human-readable report
    PLANTUML = "plantuml"   # Diagram generation
    CUSTOM = "custom"       # User-defined template
```

### 11.2 Artifact Registry

```python
class ArtifactRegistry(BaseModel):
    """
    Manages exported artifacts.
    Does NOT modify the main registry - read-only snapshots.
    """
    artifacts: dict[UUID, ExportArtifact] = {}
    
    def create_artifact(self, registry: FileSystemRegistry, format: ExportFormat, options: dict[str, Any]) -> UUID: ...
    def get_artifact(self, artifact_id: UUID) -> ExportArtifact: ...
    def delete_artifact(self, artifact_id: UUID) -> None: ...
    def list_artifacts(self) -> list[dict[str, Any]]: ...
```

### 11.3 Export Schemas

**JSON Export Schema:**
```json
{
  "version": "1.0",
  "exported_at": "2026-05-18T10:00:00Z",
  "starting_point": "/path/to/root",
  "summary": {
    "total_files": 1500,
    "total_folders": 200,
    "total_layers": 5,
    "total_contexts": 3,
    "total_relations": 45
  },
  "layers": [...],
  "nodes": [...],
  "relations": [...],
  "contexts": [...]
}
```

**GraphML Export Schema** (for visualization tools):
```xml
<?xml version="1.0" encoding="UTF-8"?>
<graphml>
  <key id="depth" for="node" attr.name="depth" attr.type="int"/>
  <key id="state" for="node" attr.name="state" attr.type="string"/>
  <key id="relation_type" for="edge" attr.name="type" attr.type="string"/>
  <graph id="fs_graph" edgedefault="directed">
    <node id="uuid-1">
      <data key="depth">0</data>
      <data key="state">created</data>
    </node>
    <edge source="uuid-1" target="uuid-2">
      <data key="relation_type">depends_on</data>
    </edge>
  </graph>
</graphml>
```

**Markdown Report Schema:**
```markdown
# File System Analysis Report

**Starting Point**: /path/to/root
**Generated**: 2026-05-18

## Summary
| Metric | Count |
|--------|-------|
| Files | 1,500 |
| Folders | 200 |
| Layers | 5 |

## Layer Distribution
| Depth | Files | Folders | Total Size |
|-------|-------|---------|------------|
| 0 | 10 | 5 | 10 MB |
| 1 | 150 | 30 | 100 MB |

## Top Contexts
1. **Backend API** (45 participants, 12 relations)
2. **Frontend Components** (30 participants, 8 relations)
```

## 12. Configuration

```python
class PersistenceConfig(BaseModel):
    adapter_type: str  # "disk" | "graph" | "relational" | "nosql"
    base_path: Optional[str] = None         # For disk adapter
    connection_string: Optional[str] = None # For DB adapters
    options: dict[str, Any] = {}

class CacheConfig(BaseModel):
    adapter_type: str  # "memory" | "graph" | "tiered" | "redis"
    max_size: int = 1000
    ttl: int = 3600
    eviction_policy: CacheInvalidationPolicy = CacheInvalidationPolicy.LRU
    graph_cache_enabled: bool = True
    graph_cache_max_paths: int = 10000       # Max cached graph traversals

class EmbeddingConfig(BaseModel):
    model: EmbeddingModel = EmbeddingModel.ALL_MINILM_L6_V2
    similarity_metric: SimilarityMetric = SimilarityMetric.COSINE
    batch_size: int = 32
    cache_enabled: bool = True

class ScanConfig(BaseModel):
    starting_point: str  # Absolute path to scan root
    max_depth: Optional[int] = None
    include_hidden: bool = False
    follow_symlinks: bool = False
    extensions_filter: Optional[list[str]] = None
    platform: OSPlatform = OSPlatform.WINDOWS
    persistence: Optional[PersistenceConfig] = None
    cache: Optional[CacheConfig] = None
    embeddings: Optional[EmbeddingConfig] = None
```

## 13. Module Structure

```
src/
├── models/
│   ├── enums.py              # NodeState, OSPlatform, SemanticRelationType, ContextScope, RelationDirection, ContentEncoding, FileType, EmbeddingModel, SimilarityMetric, CacheInvalidationPolicy, ExportFormat
│   ├── mixins.py             # VersionedMixin
│   ├── semantic_relations.py # SemanticRelation, NodeSemanticRegistry, SemanticRelationRegistry
│   ├── context.py            # Context, ContextRegistry
│   ├── content.py            # Content
│   ├── embeddings.py         # Embedding, EmbeddingRegistry
│   ├── layer.py              # Layer
│   ├── nodes.py              # FileSystemNode, FileNode, FolderNode
│   ├── starting_point.py     # StartingPointNode
│   └── registry.py           # FileSystemRegistry
├── persistence/
│   ├── base.py               # PersistenceAdapter (ABC)
│   ├── disk_file.py          # DiskFileAdapter (First Version)
│   ├── graph_db.py           # GraphDBAdapter (uses Cypher under the hood)
│   ├── relational_db.py      # RelationalDBAdapter
│   └── nosql.py              # NoSQLAdapter
├── cache/
│   ├── base.py               # CacheAdapter (ABC)
│   ├── memory.py             # InMemoryLRUCache (First Version)
│   ├── graph_cache.py        # GraphCacheAdapter
│   ├── tiered.py             # TieredCache
│   └── embedding_cache.py    # EmbeddingCacheAdapter
├── presentation/
│   ├── cli.py                # CLIPresenter (thin wrapper)
│   ├── formatters.py         # Output formatters (table, json, markdown)
│   └── error_handler.py      # Business error → user message mapping
├── artifacts/
│   ├── registry.py           # ArtifactRegistry
│   ├── exporters.py          # Export engines (JSON, GraphML, CSV, Markdown)
│   └── schemas.py            # Export schema models
├── scanner.py                # FileSystemScanner
├── path_utils.py             # Cross-platform path utilities
├── insights.py               # Analytics engine
└── encoder.py                # Embedding encoder wrapper
```

## 14. State Machine Flow

```
CREATED → RECENTLY_UPDATED → RENAMED → DELETED
                ↓
            UNCHANGED (stable)
                ↓
        RECENTLY_UPDATED (on modification)
```

## 15. Architecture Decisions

### 15.1 Adapter Pattern for Persistence
- Zero coupling to any database provider
- Easy to swap providers without changing domain logic
- Each adapter handles its own serialization/deserialization
- Registry → adapter → provider (clean separation)

### 15.2 Adapter Pattern for Cache
- Embedding encode/decode operations are expensive → caching is critical
- Cache keyed by `content_hash` not `file_path` (content can move, hash stays same)
- TTL = 0 for embeddings (don't expire, only invalidate on content change)
- Tiered cache recommended for production: RAM (hot) → Disk (warm) → DB (cold)

### 15.3 Content vs Context Separation
- **Content** = file data (bytes, text, encoding, hash)
- **Context** = semantic grouping (participants, relations, scope)
- Completely different concerns, different lifecycles, different caches

### 15.4 Embedding Strategy
- Generate embeddings only for text/code files (skip binary)
- Cache embeddings by content hash
- Batch encode during scan (not on-demand)
- Use `all-MiniLM-L6-v2` (384 dims) for offline, `text-embedding-3-small` (1536) for API-based

### 15.5 Cypher & Graph Query Languages
- **Cypher** is Neo4j's query language, not a standalone component
- It lives inside `GraphDBAdapter` as an implementation detail
- Our architecture is query-language-agnostic via `PersistenceAdapter` ABC
- Same applies to Gremlin (Amazon Neptune), GQL (upcoming standard)

### 15.6 Graph Cache
- Caches expensive graph traversal results (shortest paths, connected components, centrality)
- Invalidated when semantic relations change (tracked via `SemanticRelationRegistry.version`)
- Separate from node/embedding caches (different invalidation triggers)
- TTL = 0 (only invalidate on relation mutations, not time-based)

### 15.7 First Version Stack
- **Persistence**: `DiskFileAdapter` (JSON for nodes, deferred format decision for embeddings)
- **Cache**: `InMemoryLRUCache` + `GraphCacheAdapter` + `EmbeddingCacheAdapter`
- **Embeddings**: `all-MiniLM-L6-v2` (offline, no API dependency)
- **No external DB required** - works out of the box with disk files

### 15.8 Tech Stack Discussion
- Technology choices (file formats, embedding models, DB drivers) deferred until architecture is stable
- Architecture decisions documented here are provider-agnostic
- Adapter pattern ensures we can swap providers without refactoring domain logic

### 15.9 Presentation Layer Isolation
- CLI is a **thin wrapper** - zero business logic
- All operations delegated to `FileSystemRegistry` and use cases
- Input/Output contracts via Pydantic models (validation + formatting only)
- Error mapping layer translates business errors to user-friendly messages
- Enables future API/GUI layers without refactoring

### 15.10 Artifact Schemas
- Artifacts are **read-only snapshots** - never modify main registry
- Multiple export formats (JSON, GraphML, CSV, Markdown, PlantUML)
- Schemas designed for interoperability (Gephi, Neo4j import, visualization tools)
- Versioned export format for backward compatibility
