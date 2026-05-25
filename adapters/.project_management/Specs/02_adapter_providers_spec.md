# Adapter Providers — Design Spec

## Adapter Pattern

Three abstract providers. Already implemented; documented here for handoff completeness.

## EmbeddingAdapter

```python
class EmbeddingAdapter(ABC):
    @abstractmethod
    def embed(self, texts: list[str], /) -> np.ndarray:
        # Batch embedding: returns (N, dim) float32 array
        ...

    @abstractmethod
    def embed_query(self, text: str, /) -> np.ndarray:
        # Single query: returns (dim,) float32 array
        ...

    @property
    @abstractmethod
    def dimension(self) -> int: ...

    @property
    @abstractmethod
    def model_name(self) -> str: ...
```

**Concrete: `ONNXEmbeddingAdapter`**

- Model: `e5-small-v2` via onnxruntime (CPU)
- Normalizes output embeddings (L2)
- Batch size configurable (default 32)

## GraphDBAdapter

```python
class GraphDBAdapter(ABC):
    @abstractmethod
    def create_node_table(self, table_name: str, properties: dict[str, type], /) -> None: ...
    @abstractmethod
    def create_rel_table(self, table_name: str, src: str, dst: str, properties: dict[str, type], /) -> None: ...
    @abstractmethod
    def insert_node(self, table_name: str, properties: dict[str, Any], /) -> None: ...
    @abstractmethod
    def insert_rel(self, table_name: str, src_id: str, dst_id: str, properties: dict[str, Any], /) -> None: ...
    @abstractmethod
    def execute(self, query: str, params: dict | None, /) -> list[dict]: ...
    @abstractmethod
    def close(self) -> None: ...
```

**Concrete: `KuzuGraphAdapter`**

- Kuzu v0.11.3 embedded (Cython bindings)
- Modes: in-memory (`:memory:`) or file-backed path
- Connection opened once; `close()` flushes + releases

## VectorIndexAdapter

```python
class VectorIndexAdapter(ABC):
    @abstractmethod
    def add(self, ids: np.ndarray, vectors: np.ndarray, /) -> None: ...
    @abstractmethod
    def search(self, query: np.ndarray, k: int, /) -> tuple[np.ndarray, np.ndarray]:
        # Returns (distances, indices) each shape (k,)
        ...
    @abstractmethod
    def save(self, path: str, /) -> None: ...
    @abstractmethod
    def load(self, path: str, /) -> None: ...

    @property
    @abstractmethod
    def size(self) -> int: ...
```

**Concrete: `FaissVectorIndexAdapter`**

- Index: `IndexFlatIP` (inner product = cosine on normalized vectors)
- Wrapped in `IndexIDMap` for integer ID mapping
- Also supports `IndexFlatL2` via config

## AdapterFactory

```python
class AdapterFactory:
    @staticmethod
    def create_embedding(config: dict | None = None) -> EmbeddingAdapter: ...
    @staticmethod
    def create_graph(config: dict | None = None) -> GraphDBAdapter: ...
    @staticmethod
    def create_vector_index(config: dict | None = None) -> VectorIndexAdapter: ...
```

- All configs have sensible defaults (no-config = fully functional)
- Config keys match adapter constructor kwargs

## Key Decisions

| Decision | Rationale |
|----------|-----------|
| `positional-only parameters (/)` | Enforces clarity at call site; no accidental kwargs |
| CPU-only | ONNX CPU, Kuzu native, Faiss CPU — no GPU/CUDA dependency |
| No Docker | All libraries are C/C++ with Python bindings, pip-installable |
| AdapterFactory static | Simple; no DI framework needed at this stage |
