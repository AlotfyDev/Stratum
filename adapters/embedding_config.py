from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class EmbeddingModelConfig:
    model_name: str = "multilingual-e5-small"
    dimension: int = 384
    model_path: str = r"D:\Agent_Skills\Skill_To_Agentic_Workflow_Infra\models\multilingual-e5-small"
    provider: str = "onnx"
    device: str = "cpu"
    max_length: int = 512
    query_prefix: str = "query: "
    passage_prefix: str = "passage: "
    batch_size: int = 32
    normalize_embeddings: bool = True
