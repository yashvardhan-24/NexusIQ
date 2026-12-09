import asyncio
import logging
import math
import os
import re

import httpx

from app.core.config import get_settings
from app.providers.base import RankedCandidate, RerankerProvider

logger = logging.getLogger(__name__)
_WORD_RE = re.compile(r"[a-z0-9]+")
_CROSS_ENCODER_CACHE: dict[str, object] = {}


class LexicalCrossReranker(RerankerProvider):
    """Deterministic lexical + bigram overlap reranker combined with prior retrieval score."""

    async def rerank(
        self,
        query: str,
        candidates: list[RankedCandidate],
        top_k: int = 5,
    ) -> list[RankedCandidate]:
        if not candidates:
            return []

        query_tokens = _WORD_RE.findall(query.lower())
        query_set = set(query_tokens)
        query_bigrams = {
            (query_tokens[i], query_tokens[i + 1]) for i in range(len(query_tokens) - 1)
        }

        rescored: list[RankedCandidate] = []
        for cand in candidates:
            doc_tokens = _WORD_RE.findall(cand.content.lower())
            doc_set = set(doc_tokens)
            doc_bigrams = {(doc_tokens[i], doc_tokens[i + 1]) for i in range(len(doc_tokens) - 1)}

            unigram_overlap = len(query_set & doc_set) / max(1, len(query_set))
            bigram_overlap = len(query_bigrams & doc_bigrams) / max(1, len(query_bigrams))
            combined = min(
                0.99,
                round(0.40 * cand.score + 0.40 * unigram_overlap + 0.20 * bigram_overlap, 4),
            )

            rescored.append(
                RankedCandidate(
                    chunk_id=cand.chunk_id,
                    content=cand.content,
                    score=combined,
                    metadata=cand.metadata,
                )
            )

        rescored.sort(key=lambda item: item.score, reverse=True)
        return rescored[:top_k]


class LocalCrossEncoderReranker(RerankerProvider):
    """Open-source local ONNX cross-encoder reranker via fastembed."""

    def __init__(self, model_name: str) -> None:
        self.model_name = model_name
        self._fallback = LexicalCrossReranker()

    def _get_encoder(self):  # type: ignore[no-untyped-def]
        encoder = _CROSS_ENCODER_CACHE.get(self.model_name)
        if encoder is None:
            os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
            from fastembed.rerank.cross_encoder import TextCrossEncoder

            encoder = TextCrossEncoder(model_name=self.model_name)
            _CROSS_ENCODER_CACHE[self.model_name] = encoder
        return encoder

    async def rerank(
        self,
        query: str,
        candidates: list[RankedCandidate],
        top_k: int = 5,
    ) -> list[RankedCandidate]:
        if not candidates:
            return []

        try:
            encoder = await asyncio.to_thread(self._get_encoder)
            scores = await asyncio.to_thread(
                lambda: list(encoder.rerank(query, [c.content for c in candidates]))
            )
            rescored = [
                RankedCandidate(
                    chunk_id=cand.chunk_id,
                    content=cand.content,
                    score=round(1.0 / (1.0 + math.exp(-max(-60.0, min(60.0, float(score))))), 4),
                    metadata=cand.metadata,
                )
                for cand, score in zip(candidates, scores, strict=True)
            ]
            rescored.sort(key=lambda item: item.score, reverse=True)
            return rescored[:top_k]
        except (ImportError, OSError, RuntimeError, ValueError) as exc:
            logger.warning("Local cross-encoder unavailable (%s); falling back to lexical.", exc)
            return await self._fallback.rerank(query, candidates, top_k=top_k)


class CohereRerankerProvider(RerankerProvider):
    """Cohere Rerank API adapter."""

    def __init__(self, api_key: str, model: str = "rerank-v3.5") -> None:
        self.api_key = api_key
        self.model = model

    async def rerank(
        self,
        query: str,
        candidates: list[RankedCandidate],
        top_k: int = 5,
    ) -> list[RankedCandidate]:
        if not candidates:
            return []
        async with httpx.AsyncClient(timeout=30.0) as client:
            res = await client.post(
                "https://api.cohere.com/v2/rerank",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={
                    "model": self.model,
                    "query": query,
                    "documents": [c.content for c in candidates],
                    "top_n": min(top_k, len(candidates)),
                },
            )
            res.raise_for_status()
            payload = res.json()

        ranked: list[RankedCandidate] = []
        for item in payload.get("results", []):
            orig = candidates[int(item["index"])]
            ranked.append(
                RankedCandidate(
                    chunk_id=orig.chunk_id,
                    content=orig.content,
                    score=round(float(item["relevance_score"]), 4),
                    metadata=orig.metadata,
                )
            )
        return ranked


def get_reranker_provider() -> RerankerProvider:
    """Return configured RerankerProvider."""
    settings = get_settings()
    mode = settings.reranker_provider.lower()
    if mode == "cohere" and settings.cohere_api_key.strip():
        return CohereRerankerProvider(api_key=settings.cohere_api_key.strip())
    if mode == "local_cross_encoder" and settings.app_env != "test":
        return LocalCrossEncoderReranker(model_name=settings.local_reranker_model)
    return LexicalCrossReranker()
