# Embeddings Model

Vector embeddings for content similarity search.

## Enums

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
```

## Embedding

```python
class Embedding(VersionedMixin):
    """
    Represents a vector embedding for a file's content.
    Used for semantic similarity search between files.
    """
    id: UUID = Field(default_factory=uuid4)
    source_file_id: UUID                      # Links to ContentNode.content
    vector: list[float]                        # The embedding vector
    model: EmbeddingModel
    dimensions: int                            # Vector dimensionality (e.g., 384, 1536, 3072)
    similarity_metric: SimilarityMetric = SimilarityMetric.COSINE
    content_hash: str                          # For cache invalidation
    created_at: datetime = Field(default_factory=datetime.now)
    
    class Config:
        # Pydantic v2: allow numpy arrays or large lists
        arbitrary_types_allowed = True
```

## EmbeddingRegistry

```python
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
