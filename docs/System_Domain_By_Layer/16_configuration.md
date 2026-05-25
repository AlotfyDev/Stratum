# Configuration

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
