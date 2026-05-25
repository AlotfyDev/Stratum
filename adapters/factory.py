from adapters.embedding import ONNXEmbeddingAdapter
from adapters.embedding_config import EmbeddingModelConfig
from adapters.graph import KuzuGraphAdapter
from adapters.vector_index import FaissVectorIndexAdapter
from adapters.interfaces import EmbeddingAdapter, GraphDBAdapter, VectorIndexAdapter


class AdapterFactory:
    @staticmethod
    def create_embedding(model_dir: str | None = None) -> EmbeddingAdapter:
        config = EmbeddingModelConfig(model_path=model_dir) if model_dir else EmbeddingModelConfig()
        return ONNXEmbeddingAdapter(config)

    @staticmethod
    def create_graph(database_path: str = ":memory:") -> GraphDBAdapter:
        return KuzuGraphAdapter(database_path)

    @staticmethod
    def create_vector_index(dimension: int = 384, metric: str = "ip") -> VectorIndexAdapter:
        return FaissVectorIndexAdapter(dimension, metric)
