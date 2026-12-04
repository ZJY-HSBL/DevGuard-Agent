"""Pluggable embedding provider.

- LocalHashEmbedding: deterministic, NO semantic meaning. Used only for offline
  demo/tests; always reported as mode="local_hash" (not a real semantic model).
- Real embedding providers (sentence-transformers / API) can implement the same
  interface and are selected via configuration when available.
"""

from __future__ import annotations

import hashlib
from abc import ABC, abstractmethod

import numpy as np


class EmbeddingProvider(ABC):
    is_semantic: bool = False
    name: str = "base"

    @abstractmethod
    def embed(self, texts: list[str]) -> np.ndarray:
        """Return an (n, dim) float32 matrix."""
        ...

    @property
    def dim(self) -> int:
        return 0


class LocalHashEmbedding(EmbeddingProvider):
    """Deterministic bag-of-token-hashes embedding. NOT semantic."""

    is_semantic = False
    name = "local_hash"

    def __init__(self, dim: int = 256):
        self._dim = dim

    @property
    def dim(self) -> int:
        return self._dim

    def embed(self, texts: list[str]) -> np.ndarray:
        matrix = np.zeros((len(texts), self._dim), dtype="float32")
        for i, text in enumerate(texts):
            tokens = text.lower().split()
            for token in tokens:
                h = int.from_bytes(hashlib.md5(token.encode()).digest()[:4], "little")
                matrix[i, h % self._dim] += 1.0
            norm = np.linalg.norm(matrix[i])
            if norm > 0:
                matrix[i] /= norm
        return matrix
