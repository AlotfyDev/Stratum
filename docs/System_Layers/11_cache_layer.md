# Cache/Memory Layer

All caching goes through **adapters** - zero coupling to any provider.

## Base Cache Adapter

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

## Cache Strategies for Embeddings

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

## Embedding Cache Adapter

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

## Node Cache Adapter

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

## Graph Cache Adapter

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

## Cache Invalidation Strategy

```python
class CacheInvalidationPolicy(str, Enum):
    ON_WRITE = "on_write"           # Invalidate on any mutation
    TTL_BASED = "ttl_based"         # Time-to-live expiration
    LRU = "lru"                     # Least recently used eviction
    CONTENT_HASH = "content_hash"   # Invalidate when content hash changes
    VERSION_BASED = "version_based" # Invalidate when node.version changes
```
