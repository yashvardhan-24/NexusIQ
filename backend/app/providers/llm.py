import json
import re
from collections.abc import AsyncIterator

import httpx

from app.core.config import get_settings
from app.providers.base import LLMProvider

_SOURCE_BLOCK_RE = re.compile(r"\[(\d+)\]\s+([^\n]+)\n([^\n]+(?:\n(?!\[\d+\])[^\n]+)*)")


class GroundedFallbackLLMProvider(LLMProvider):
    """Deterministic context-grounded synthesizer for key-free local dev and tests."""

    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        matches = _SOURCE_BLOCK_RE.findall(user_prompt)
        if not matches:
            return (
                "I could not find relevant information in your authorized collections "
                "to answer this question."
            )

        bullets: list[str] = []
        for idx, header, body in matches[:3]:
            snippet = " ".join(body.strip().split())
            if len(snippet) > 260:
                snippet = snippet[:257].rstrip() + "..."
            bullets.append(f"{snippet} [{idx}] ({header.strip()})")

        return "Based on your authorized enterprise documents:\n\n" + "\n\n".join(bullets)

    async def stream(self, system_prompt: str, user_prompt: str) -> AsyncIterator[str]:
        full = await self.generate(system_prompt, user_prompt)
        words = full.split(" ")
        for i, word in enumerate(words):
            yield word if i == len(words) - 1 else f"{word} "


class OpenAILLMProvider(LLMProvider):
    """OpenAI Chat Completions adapter with streaming support."""

    def __init__(self, api_key: str, model: str) -> None:
        self.api_key = api_key
        self.model = model

    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        async with httpx.AsyncClient(timeout=90.0) as client:
            res = await client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={
                    "model": self.model,
                    "temperature": 0.1,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
            )
            res.raise_for_status()
            data = res.json()
        return str(data["choices"][0]["message"]["content"])

    async def stream(self, system_prompt: str, user_prompt: str) -> AsyncIterator[str]:
        async with (
            httpx.AsyncClient(timeout=120.0) as client,
            client.stream(
                "POST",
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={
                    "model": self.model,
                    "temperature": 0.1,
                    "stream": True,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
            ) as response,
        ):
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line.startswith("data: "):
                    continue
                payload = line[6:].strip()
                if payload == "[DONE]":
                    break
                chunk = json.loads(payload)
                delta = chunk["choices"][0].get("delta", {}).get("content")
                if delta:
                    yield str(delta)


class GeminiLLMProvider(LLMProvider):
    """Google Gemini REST adapter with SSE streaming support."""

    def __init__(self, api_key: str, model: str) -> None:
        self.api_key = api_key
        self.model = model.removeprefix("models/")

    def _payload(self, system_prompt: str, user_prompt: str) -> dict[str, object]:
        return {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {"temperature": 0.1},
        }

    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent"
        )
        async with httpx.AsyncClient(timeout=90.0) as client:
            res = await client.post(
                url,
                headers={"x-goog-api-key": self.api_key},
                json=self._payload(system_prompt, user_prompt),
            )
            res.raise_for_status()
            data = res.json()
        parts = data["candidates"][0]["content"]["parts"]
        return "".join(str(p.get("text", "")) for p in parts)

    async def stream(self, system_prompt: str, user_prompt: str) -> AsyncIterator[str]:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:streamGenerateContent?alt=sse"
        )
        async with (
            httpx.AsyncClient(timeout=120.0) as client,
            client.stream(
                "POST",
                url,
                headers={"x-goog-api-key": self.api_key},
                json=self._payload(system_prompt, user_prompt),
            ) as response,
        ):
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line.startswith("data: "):
                    continue
                payload = line[6:].strip()
                if not payload or payload == "[DONE]":
                    continue
                chunk = json.loads(payload)
                candidates = chunk.get("candidates") or []
                if not candidates:
                    continue
                parts = candidates[0].get("content", {}).get("parts", [])
                for part in parts:
                    text = part.get("text")
                    if text:
                        yield str(text)


def get_llm_provider() -> LLMProvider:
    """Resolve LLMProvider from config (explicit provider or auto-detect keys)."""
    settings = get_settings()
    mode = settings.llm_provider.lower()
    if mode == "mock":
        return GroundedFallbackLLMProvider()
    if (mode in {"gemini", "auto"}) and settings.gemini_api_key.strip():
        return GeminiLLMProvider(
            api_key=settings.gemini_api_key.strip(),
            model=settings.gemini_chat_model,
        )
    if (mode in {"openai", "auto"}) and settings.openai_api_key.strip():
        return OpenAILLMProvider(
            api_key=settings.openai_api_key.strip(),
            model=settings.openai_chat_model,
        )
    return GroundedFallbackLLMProvider()
