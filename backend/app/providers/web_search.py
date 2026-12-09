import asyncio
import logging
from dataclasses import dataclass

from app.core.config import get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class WebSearchResult:
    title: str
    url: str
    snippet: str


class DuckDuckGoSearchProvider:
    """Free public web search via DuckDuckGo (ddgs), requiring zero API keys."""

    def _search_sync(self, query: str, max_results: int) -> list[WebSearchResult]:
        from ddgs import DDGS

        results: list[WebSearchResult] = []
        with DDGS() as ddgs:
            for item in ddgs.text(query, max_results=max_results):
                results.append(
                    WebSearchResult(
                        title=str(item.get("title", "Web Result")),
                        url=str(item.get("href", "")),
                        snippet=str(item.get("body", "")),
                    )
                )
        return results

    async def search(self, query: str, max_results: int = 4) -> list[WebSearchResult]:
        settings = get_settings()
        if settings.web_search_provider == "none" or settings.app_env == "test":
            return []
        try:
            return await asyncio.to_thread(self._search_sync, query, max_results)
        except (ImportError, OSError, RuntimeError, TimeoutError, ValueError) as exc:
            logger.warning("DuckDuckGo search failed (%s)", exc)
            return []


def get_web_search_provider() -> DuckDuckGoSearchProvider:
    return DuckDuckGoSearchProvider()
