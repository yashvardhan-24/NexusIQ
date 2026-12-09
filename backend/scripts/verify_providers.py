"""Live smoke test for configured AI, local cross-encoder reranker, and DuckDuckGo providers."""

import asyncio

from app.core.config import get_settings
from app.providers.base import RankedCandidate
from app.providers.embeddings import get_embedding_provider
from app.providers.llm import get_llm_provider
from app.providers.reranker import get_reranker_provider
from app.providers.web_search import get_web_search_provider


async def main() -> None:
    get_settings.cache_clear()
    embedder = get_embedding_provider()
    llm = get_llm_provider()
    reranker = get_reranker_provider()
    web = get_web_search_provider()

    print(
        "Active Providers:",
        type(embedder).__name__,
        type(llm).__name__,
        type(reranker).__name__,
        type(web).__name__,
    )

    vec = await embedder.embed_query("What is the leave policy after 2 years?")
    print("Embedding dim:", len(vec))

    ranked = await reranker.rerank(
        "leave policy after 2 years",
        [
            RankedCandidate("1", "Today's weather forecast is sunny.", 0.5, {}),
            RankedCandidate(
                "2",
                "Employees completing two years receive 22 days of annual paid leave.",
                0.5,
                {},
            ),
        ],
        top_k=1,
    )
    print("Reranker top chunk:", ranked[0].chunk_id, "score:", ranked[0].score)

    answer = await llm.generate(
        "Answer strictly using the numbered source and cite [1].",
        "[1] Handbook p.18: Employees completing two years receive 22 days annual leave.\n"
        "Question: What is our leave policy after two years?",
    )
    print("LLM answer:", answer.strip()[:200])

    hits = await web.search("FastAPI Python framework", max_results=2)
    print("Web search hits:", len(hits))


if __name__ == "__main__":
    asyncio.run(main())
