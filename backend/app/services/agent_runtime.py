import re
import time
import uuid
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Agent, User
from app.providers.base import LLMProvider
from app.providers.llm import GroundedFallbackLLMProvider, get_llm_provider
from app.providers.web_search import get_web_search_provider
from app.services.rag_service import resolve_scoped_collections, retrieve_and_rerank

AGENT_TOOLS: dict[str, dict[str, str]] = {
    "knowledge_search": {
        "name": "knowledge_search",
        "description": "Permission-scoped hybrid retrieval across authorized collections.",
    },
    "web_search": {
        "name": "web_search",
        "description": "Free public web search via DuckDuckGo for external context.",
    },
    "document_summarize": {
        "name": "document_summarize",
        "description": "Synthesize retrieved excerpts into concise grounded bullet points.",
    },
    "structured_extract": {
        "name": "structured_extract",
        "description": "Extract numeric thresholds, durations, percentages, and key obligations.",
    },
    "citation_verify": {
        "name": "citation_verify",
        "description": "Verify inline [N] markers map to retrieved source chunk indices.",
    },
}

_FACT_RE = re.compile(
    r"\b(\d+(?:\.\d+)?\s*(?:days?|months?|years?|percent|%|\$|USD|EUR))\b",
    re.IGNORECASE,
)
_CITE_MARKER_RE = re.compile(r"\[(\d+)\]")


class AgentExecutionState(TypedDict, total=False):
    input_text: str
    scoped_collection_ids: list[uuid.UUID]
    citations: list[dict[str, object]]
    extracted_facts: list[str]
    output_text: str
    trace_steps: list[dict[str, object]]


def _extract_structured_facts(citations: list[dict[str, object]]) -> list[str]:
    facts: list[str] = []
    for cit in citations:
        excerpt = str(cit.get("excerpt", ""))
        matches = _FACT_RE.findall(excerpt)
        if matches:
            facts.append(
                f"[{cit['index']}] {cit['document_title']}: {', '.join(dict.fromkeys(matches))}"
            )
    return facts


def build_agent_graph(
    db: AsyncSession,
    *,
    agent: Agent,
    user: User,
    llm: LLMProvider | None = None,
):  # type: ignore[no-untyped-def]
    """Compile a LangGraph runtime for a configured enterprise agent."""
    llm_backend = llm or get_llm_provider()
    enabled_tools = set(agent.allowed_tools)

    async def load_scope(state: AgentExecutionState) -> AgentExecutionState:
        t0 = time.perf_counter()
        requested = (
            [uuid.UUID(cid) for cid in agent.allowed_collection_ids]
            if agent.allowed_collection_ids
            else None
        )
        scoped = await resolve_scoped_collections(db, user=user, requested_ids=requested)
        elapsed = max(1, int((time.perf_counter() - t0) * 1000))
        steps = list(state.get("trace_steps", []))
        steps.append(
            {
                "step": "1. load_scope",
                "tool": "rbac_acl_guard",
                "detail": f"Resolved {len(scoped)} permitted collection(s) for role={user.role}",
                "duration_ms": elapsed,
            }
        )
        return {"scoped_collection_ids": scoped, "trace_steps": steps}

    async def execute_tools(state: AgentExecutionState) -> AgentExecutionState:
        steps = list(state.get("trace_steps", []))
        scoped = state.get("scoped_collection_ids", [])
        citations: list[dict[str, object]] = []
        facts: list[str] = []

        if enabled_tools & {"knowledge_search", "document_summarize", "structured_extract"}:
            t0 = time.perf_counter()
            if scoped:
                _, cit_objs = await retrieve_and_rerank(
                    db,
                    user=user,
                    query=state["input_text"],
                    collection_ids=scoped,
                    top_k=5,
                )
                citations = [c.model_dump() for c in cit_objs]
            elapsed = max(1, int((time.perf_counter() - t0) * 1000))
            steps.append(
                {
                    "step": "2. knowledge_search",
                    "tool": "knowledge_search",
                    "detail": f"Retrieved & reranked {len(citations)} authorized excerpt(s)",
                    "duration_ms": elapsed,
                }
            )

        if "web_search" in enabled_tools:
            t_web = time.perf_counter()
            web_hits = await get_web_search_provider().search(state["input_text"], max_results=3)
            for hit in web_hits:
                citations.append(
                    {
                        "index": len(citations) + 1,
                        "chunk_id": f"web-{len(citations) + 1}",
                        "document_id": hit.url or "web",
                        "document_title": hit.title,
                        "collection_id": "web",
                        "collection_name": "Web Search (DuckDuckGo)",
                        "page_number": 1,
                        "section_title": hit.url,
                        "score": 0.5,
                        "excerpt": hit.snippet,
                    }
                )
            elapsed_web = max(1, int((time.perf_counter() - t_web) * 1000))
            steps.append(
                {
                    "step": "2b. web_search",
                    "tool": "web_search",
                    "detail": f"Retrieved {len(web_hits)} DuckDuckGo web result(s)",
                    "duration_ms": elapsed_web,
                }
            )

        if "structured_extract" in enabled_tools:
            t1 = time.perf_counter()
            facts = _extract_structured_facts(citations)
            elapsed = max(1, int((time.perf_counter() - t1) * 1000))
            steps.append(
                {
                    "step": "3. structured_extract",
                    "tool": "structured_extract",
                    "detail": f"Extracted {len(facts)} quantitative/obligation fact group(s)",
                    "duration_ms": elapsed,
                }
            )

        return {"citations": citations, "extracted_facts": facts, "trace_steps": steps}

    async def synthesize_output(state: AgentExecutionState) -> AgentExecutionState:
        t0 = time.perf_counter()
        steps = list(state.get("trace_steps", []))
        citations = state.get("citations", [])
        facts = state.get("extracted_facts", [])

        if isinstance(llm_backend, GroundedFallbackLLMProvider):
            if not citations:
                output = (
                    f"Agent '{agent.name}' found no matching evidence in your authorized "
                    "collections for this request."
                )
            else:
                lines = [f"### {agent.name} Output", ""]
                for cit in citations[:3]:
                    excerpt = " ".join(str(cit.get("excerpt", "")).split())
                    lines.append(f"- {excerpt[:220]} [{cit['index']}] ({cit['document_title']})")
                if facts:
                    lines.extend(["", "**Extracted Key Metrics:**", *[f"- {f}" for f in facts]])
                output = "\n".join(lines)
        else:
            context_lines = [
                f"[{c['index']}] {c['document_title']} (p.{c['page_number']}): {c['excerpt']}"
                for c in citations
            ]
            system_msg = agent.system_prompt.strip() or (
                f"You are {agent.name}. {agent.role}. Ground all claims strictly in sources with [N]."
            )
            user_msg = (
                f"Task: {state['input_text']}\n\n"
                f"Extracted Facts:\n{chr(10).join(facts) or 'None'}\n\n"
                f"Authorized Sources:\n{chr(10).join(context_lines) or 'None'}"
            )
            output = await llm_backend.generate(system_msg, user_msg)

        elapsed = max(1, int((time.perf_counter() - t0) * 1000))
        steps.append(
            {
                "step": "4. synthesize_output",
                "tool": "document_summarize" if "document_summarize" in enabled_tools else "llm",
                "detail": f"Generated {len(output)} chars grounded response",
                "duration_ms": elapsed,
            }
        )
        return {"output_text": output, "trace_steps": steps}

    async def verify_citations(state: AgentExecutionState) -> AgentExecutionState:
        steps = list(state.get("trace_steps", []))
        if "citation_verify" not in enabled_tools:
            return {"trace_steps": steps}

        t0 = time.perf_counter()
        valid_indices = {int(str(c["index"])) for c in state.get("citations", [])}
        used_indices = {int(m) for m in _CITE_MARKER_RE.findall(state.get("output_text", ""))}
        invalid = used_indices - valid_indices
        elapsed = max(1, int((time.perf_counter() - t0) * 1000))
        detail = (
            f"Verified {len(used_indices)} citation reference(s) against retrieved chunks"
            if not invalid
            else f"Flagged ungrounded citation index(es): {sorted(invalid)}"
        )
        steps.append(
            {
                "step": "5. citation_verify",
                "tool": "citation_verify",
                "detail": detail,
                "duration_ms": elapsed,
            }
        )
        return {"trace_steps": steps}

    graph = StateGraph(AgentExecutionState)
    graph.add_node("load_scope", load_scope)
    graph.add_node("execute_tools", execute_tools)
    graph.add_node("synthesize_output", synthesize_output)
    graph.add_node("verify_citations", verify_citations)

    graph.add_edge(START, "load_scope")
    graph.add_edge("load_scope", "execute_tools")
    graph.add_edge("execute_tools", "synthesize_output")
    graph.add_edge("synthesize_output", "verify_citations")
    graph.add_edge("verify_citations", END)
    return graph.compile()
