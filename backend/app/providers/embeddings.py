import hashlib
import math
import re

import httpx

from app.core.config import get_settings
from app.providers.base import EmbeddingProvider

_TOKEN_RE = re.compile(r"[a-z0-9]+")


class DeterministicEmbeddingProvider(EmbeddingProvider):
    """Offline deterministic feature-hashing embedder for tests and key-free local dev."""

    def __init__(self, dimensions: int = 1536) -> None:
        self.dimensions = dimensions

    def _embed_one(self, text: str) -> list[float]:
        vec = [0.0] * self.dimensions
        tokens = _TOKEN_RE.findall(text.lower())
        if not tokens:
            vec[0] = 1.0
            return vec

        for token in tokens:
            digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
            bucket = int.from_bytes(digest[:4], "big") % self.dimensions
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[bucket] += sign

        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(text) for text in texts]

    async def embed_query(self, text: str) -> list[float]:
        return self._embed_one(text)


class OpenAIEmbeddingProvider(EmbeddingProvider):
    """OpenAI REST embeddings adapter."""

    def __init__(self, api_key: str, model: str, dimensions: int = 1536) -> None:
        self.api_key = api_key
        self.model = model
        self.dimensions = dimensions

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        async with httpx.AsyncClient(timeout=60.0) as client:
            res = await client.post(
                "https://api.openai.com/v1/embeddings",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={"model": self.model, "input": texts},
            )
            res.raise_for_status()
            payload = res.json()
        data = sorted(payload["data"], key=lambda item: item["index"])
        return [list(map(float, item["embedding"])) for item in data]

    async def embed_query(self, text: str) -> list[float]:
        vectors = await self.embed_documents([text])
        return vectors[0]


class GeminiEmbeddingProvider(EmbeddingProvider):
    """Google Gemini REST embeddings adapter with configurable output dimensionality."""

    def __init__(self, api_key: str, model: str, dimensions: int = 1536) -> None:
        self.api_key = api_key
        self.model = model.removeprefix("models/")
        self.dimensions = dimensions

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        requests = [
            {
                "model": f"models/{self.model}",
                "content": {"parts": [{"text": text}]},
                "outputDimensionality": self.dimensions,
            }
            for text in texts
        ]
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:batchEmbedContents"
        )
        async with httpx.AsyncClient(timeout=60.0) as client:
            res = await client.post(
                url,
                headers={"x-goog-api-key": self.api_key},
                json={"requests": requests},
            )
            res.raise_for_status()
            payload = res.json()
        return [list(map(float, item["values"])) for item in payload["embeddings"]]

    async def embed_query(self, text: str) -> list[float]:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:embedContent"
        )
        async with httpx.AsyncClient(timeout=60.0) as client:
            res = await client.post(
                url,
                headers={"x-goog-api-key": self.api_key},
                json={
                    "content": {"parts": [{"text": text}]},
                    "outputDimensionality": self.dimensions,
                },
            )
            res.raise_for_status()
            payload = res.json()
        return list(map(float, payload["embedding"]["values"]))


def get_embedding_provider() -> EmbeddingProvider:
    """Resolve EmbeddingProvider from config (explicit provider or auto-detect keys)."""
    settings = get_settings()
    mode = settings.embedding_provider.lower()
    if mode == "mock":
        return DeterministicEmbeddingProvider(dimensions=settings.embedding_dimensions)
    if (mode in {"gemini", "auto"}) and settings.gemini_api_key.strip():
        return GeminiEmbeddingProvider(
            api_key=settings.gemini_api_key.strip(),
            model=settings.gemini_embedding_model,
            dimensions=settings.embedding_dimensions,
        )
    if (mode in {"openai", "auto"}) and settings.openai_api_key.strip():
        return OpenAIEmbeddingProvider(
            api_key=settings.openai_api_key.strip(),
            model=settings.openai_embedding_model,
            dimensions=settings.embedding_dimensions,
        )
    return DeterministicEmbeddingProvider(dimensions=settings.embedding_dimensions)
