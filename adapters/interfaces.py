"""
Stratum — Adapter Provider Interfaces
======================================

Abstract contracts for embedding, graph-database, and vector-index
providers in the Stratum pipeline.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

import numpy as np


class EmbeddingAdapter(ABC):
    """Abstract embedding provider."""

    @abstractmethod
    def embed(self, texts: list[str], /) -> np.ndarray:
        """Batch embed texts. Returns float32 array of shape (N, dim)."""

    @abstractmethod
    def embed_query(self, text: str, /) -> np.ndarray:
        """Single query embedding. Returns float32 array of shape (dim,)."""

    @property
    @abstractmethod
    def dimension(self) -> int:
        """Embedding vector dimension."""

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Name of the embedding model in use."""


class GraphDBAdapter(ABC):
    """Abstract graph-database provider."""

    @abstractmethod
    def create_node_table(self, name: str, schema: dict[str, str], pk: str, /) -> None:
        """Create a node table with the given schema (name → type) and primary key."""

    @abstractmethod
    def create_rel_table(self, name: str, from_table: str, to_table: str, props: dict[str, str], /) -> None:
        """Create a relationship table linking from_table to to_table with optional properties."""

    @abstractmethod
    def insert_node(self, table: str, props: dict, /) -> None:
        """Insert a node into the given table."""

    @abstractmethod
    def insert_rel(self, table: str, from_key: Any, to_key: Any, props: dict, /) -> None:
        """Insert a relationship between two nodes."""

    @abstractmethod
    def update_node(self, table: str, id_val: Any, props: dict, /) -> None:
        """Update properties of an existing node identified by its primary key id."""

    @abstractmethod
    def execute(self, query: str, params: dict | None = None, /) -> list[dict]:
        """Execute an arbitrary query and return rows as dicts."""

    @abstractmethod
    def close(self) -> None:
        """Close the database connection."""


class VectorIndexAdapter(ABC):
    """Abstract vector-index provider."""

    @abstractmethod
    def add(self, vectors: np.ndarray, ids: list[int], /) -> None:
        """Add vectors with corresponding ids to the index."""

    @abstractmethod
    def remove(self, ids: list[int], /) -> None:
        """Remove vectors with the given ids from the index. No-op for missing ids."""

    @abstractmethod
    def search(self, query: np.ndarray, k: int, /) -> tuple[list[int], list[float]]:
        """Search k nearest neighbours. Returns (ids, distances)."""

    @abstractmethod
    def save(self, path: str, /) -> None:
        """Persist the index to disk."""

    @abstractmethod
    def load(self, path: str, /) -> None:
        """Load the index from disk."""

    @property
    @abstractmethod
    def size(self) -> int:
        """Number of vectors currently in the index."""
