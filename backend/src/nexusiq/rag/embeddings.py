"""Provider-agnostic text embedding abstraction with local multilingual ONNX default."""

from __future__ import annotations

from collections.abc import Sequence
from functools import lru_cache
from typing import Protocol

from fastembed import TextEmbedding

DEFAULT_MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
EMBEDDING_DIMENSION = 384


class EmbeddingProvider(Protocol):
    """Contract for embedding document passages and search queries."""

    @property
    def dimension(self) -> int: ...

    def embed_passages(self, texts: Sequence[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class FastEmbedMultilingualProvider:
    """Local ONNX multilingual embedding provider (English + Portuguese)."""

    def __init__(self, model_name: str = DEFAULT_MODEL_NAME) -> None:
        self.model_name = model_name
        self._model = TextEmbedding(model_name=model_name)

    @property
    def dimension(self) -> int:
        return EMBEDDING_DIMENSION

    def embed_passages(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed document chunks into 384-dim normalized multilingual vectors."""
        if not texts:
            return []
        vectors = list(self._model.embed(list(texts)))
        return [vec.tolist() for vec in vectors]

    def embed_query(self, text: str) -> list[float]:
        """Embed a search query into a 384-dim multilingual vector."""
        vec = next(iter(self._model.embed([text])))
        return [float(x) for x in vec.tolist()]


@lru_cache
def get_embedding_provider() -> FastEmbedMultilingualProvider:
    """Return a cached singleton embedding model instance."""
    return FastEmbedMultilingualProvider()
