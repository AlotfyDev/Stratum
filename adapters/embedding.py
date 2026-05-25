"""
Stratum — ONNX Embedding Adapter
=================================

Concrete embedding provider using multilingual-e5-small via ONNX Runtime.
"""

from __future__ import annotations

import os
from collections.abc import Sequence

import numpy as np
import onnxruntime
from transformers import AutoTokenizer

from adapters.interfaces import EmbeddingAdapter
from adapters.embedding_config import EmbeddingModelConfig


class ONNXEmbeddingAdapter(EmbeddingAdapter):
    """Embedding provider backed by ONNX model, configurable via EmbeddingModelConfig."""

    def __init__(self, config: EmbeddingModelConfig | None = None) -> None:
        self._config = config or EmbeddingModelConfig()
        model_path = os.fspath(self._config.model_path)
        self._tokenizer = AutoTokenizer.from_pretrained(model_path)
        self._session = onnxruntime.InferenceSession(
            os.path.join(model_path, "onnx", "model.onnx"),
            providers=["CPUExecutionProvider"],
        )
        self._dimension = self._config.dimension
        self._model_name = self._config.model_name

    @staticmethod
    def _mean_pool_and_normalize(
        last_hidden: np.ndarray, attention_mask: np.ndarray
    ) -> np.ndarray:
        mask = attention_mask.astype(np.float32)[..., np.newaxis]
        summed = np.sum(last_hidden * mask, axis=1)
        count = np.clip(np.sum(mask, axis=1), a_min=1e-9, a_max=None)
        embedding = summed / count
        norm = np.linalg.norm(embedding, axis=1, keepdims=True)
        return embedding / np.clip(norm, a_min=1e-12, a_max=None)

    def _build_ort_inputs(self, encoded: dict) -> dict:
        ort_inputs = {}
        for inp in self._session.get_inputs():
            if inp.name in encoded:
                val = encoded[inp.name]
                val = val.astype(np.int64)
                ort_inputs[inp.name] = val
            elif inp.name == "token_type_ids":
                ort_inputs[inp.name] = np.zeros_like(encoded["input_ids"], dtype=np.int64)
        return ort_inputs

    def embed(self, texts: list[str], /) -> np.ndarray:
        encoded = self._tokenizer(
            [f"passage: {t}" for t in texts],
            padding=True,
            truncation=True,
            max_length=512,
            return_tensors="np",
        )
        ort_inputs = self._build_ort_inputs(encoded)
        (last_hidden,) = self._session.run(None, ort_inputs)
        return self._mean_pool_and_normalize(last_hidden, encoded["attention_mask"])

    def embed_query(self, text: str, /) -> np.ndarray:
        encoded = self._tokenizer(
            f"query: {text}",
            padding=True,
            truncation=True,
            max_length=512,
            return_tensors="np",
        )
        ort_inputs = self._build_ort_inputs(encoded)
        (last_hidden,) = self._session.run(None, ort_inputs)
        pooled = self._mean_pool_and_normalize(last_hidden, encoded["attention_mask"])
        return pooled[0]

    @property
    def dimension(self) -> int:
        return self._dimension

    @property
    def model_name(self) -> str:
        return self._model_name
