from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass


@dataclass(frozen=True)
class RankedCandidate:
    """Represents a retrieved chunk scored by a reranker."""

    chunk_id: str
    content: str
    score: float
    metadata: dict[str, object]


class LLMProvider(ABC):
    """Abstract interface for text and streaming generation providers."""

    @abstractmethod
    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        """Generate a complete response."""

    @abstractmethod
    async def stream(self, system_prompt: str, user_prompt: str) -> AsyncIterator[str]:
        """Stream response tokens incrementally."""


class EmbeddingProvider(ABC):
    """Abstract interface for dense vector embedding providers."""

    @abstractmethod
    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Generate embeddings for document chunks."""

    @abstractmethod
    async def embed_query(self, text: str) -> list[float]:
        """Generate an embedding for a single search query."""


class RerankerProvider(ABC):
    """Abstract interface for cross-encoder or API rerankers."""

    @abstractmethod
    async def rerank(
        self,
        query: str,
        candidates: list[RankedCandidate],
        top_k: int = 5,
    ) -> list[RankedCandidate]:
        """Reorder retrieved candidates by relevance to query."""


class StorageProvider(ABC):
    """Abstract interface for S3-compatible document object storage."""

    @abstractmethod
    async def put_object(self, key: str, data: bytes, content_type: str) -> str:
        """Store raw document bytes and return the storage key."""

    @abstractmethod
    async def get_object(self, key: str) -> bytes:
        """Retrieve raw document bytes by key."""

    @abstractmethod
    async def delete_object(self, key: str) -> None:
        """Delete an object by key."""
