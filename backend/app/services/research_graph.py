import re
import uuid
from collections.abc import Awaitable, Callable
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ResearchJobStatus, User
from app.providers.base import EmbeddingProvider, LLMProvider, RerankerProvider
from app.providers.llm import GroundedFallbackLLMProvider, get_llm_provider
from app.providers.web_search import get_web_search_provider
from app.services.rag_service import retrieve_and_rerank

_NUM_UNIT_RE = re.compile(r"\b(\d+)[\s-]*(days?|months?|years?|percent|%)\b", re.IGNORECASE)

StageHook = Callable[[ResearchJobStatus, int, dict[str, object] | None], Awaitable[None]]


class ResearchState(TypedDict, total=False):
    query: str
    sub_queries: list[str]
    citations: list[dict[str, object]]
    findings: list[dict[str, object]]
    conflicts: list[str]
    report_markdown: str


def _deterministic_sub_queries(query: str) -> list[str]:
    cleaned = " ".join(query.strip().split())
    parts = [p.strip(" ?.") for p in re.split(r"[;,]|\band\b|\bvs\.?\b", cleaned) if p.strip()]
    queries: list[str] = [cleaned]
    for part in parts:
        if len(part) >= 8 and part.lower() != cleaned.lower():
            queries.append(part)
    if len(queries) < 3:
        queries.append(f"Policy requirements and thresholds for {cleaned}")
    if len(queries) < 3:
        queries.append(f"Exceptions, risks, or audit obligations regarding {cleaned}")
    seen: set[str] = set()
    unique: list[str] = []
    for item in queries:
        key = item.lower()
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return unique[:3]


def _detect_conflicts(citations: list[dict[str, object]]) -> list[str]:
    """Flag numeric policy/SLA discrepancies across distinct source documents."""
    conflicts: list[str] = []
    unit_mentions: dict[str, list[tuple[str, str]]] = {}

    for cit in citations:
        doc_title = str(cit.get("document_title", "Document"))
        excerpt = str(cit.get("excerpt", ""))
        for num, raw_unit in _NUM_UNIT_RE.findall(excerpt):
            unit = raw_unit.lower().rstrip("s")
            unit_mentions.setdefault(unit, []).append((doc_title, f"{num} {raw_unit}"))

    for unit, mentions in unit_mentions.items():
        distinct_vals = {val.lower() for _, val in mentions}
        distinct_docs = {doc for doc, _ in mentions}
        if len(distinct_vals) > 1 and len(distinct_docs) > 1:
            summary = "; ".join(f"{doc}: {val}" for doc, val in mentions[:4])
            conflicts.append(
                f"Differing '{unit}' figures observed across sources ({summary})."
            )
    return conflicts


def build_research_graph(
    db: AsyncSession,
    *,
    user: User,
    collection_ids: list[uuid.UUID] | None,
    include_web_search: bool = False,
    on_stage: StageHook | None = None,
    llm: LLMProvider | None = None,
    embedder: EmbeddingProvider | None = None,
    reranker: RerankerProvider | None = None,
):  # type: ignore[no-untyped-def]
    """Build and compile a 4-node LangGraph workflow for permission-scoped Research AI."""
    llm_backend = llm or get_llm_provider()

    async def plan_queries(state: ResearchState) -> ResearchState:
        query = state["query"]
        if on_stage:
            await on_stage(ResearchJobStatus.PLANNING, 25, None)

        sub_queries: list[str]
        if isinstance(llm_backend, GroundedFallbackLLMProvider):
            sub_queries = _deterministic_sub_queries(query)
        else:
            raw = await llm_backend.generate(
                "Decompose the enterprise research question into 3 concise, distinct search "
                "sub-questions, one per line, with no numbering.",
                query,
            )
            lines = [ln.strip("-•0123456789. ").strip() for ln in raw.splitlines() if ln.strip()]
            sub_queries = lines[:3] if len(lines) >= 2 else _deterministic_sub_queries(query)

        if on_stage:
            await on_stage(ResearchJobStatus.PLANNING, 30, {"sub_queries": sub_queries})
        return {"sub_queries": sub_queries}

    async def gather_evidence(state: ResearchState) -> ResearchState:
        if on_stage:
            await on_stage(ResearchJobStatus.GATHERING, 50, None)

        deduped: dict[str, dict[str, object]] = {}
        for sub_q in state.get("sub_queries", [state["query"]]):
            _, cits = await retrieve_and_rerank(
                db,
                user=user,
                query=sub_q,
                collection_ids=collection_ids,
                top_k=4,
                embedder=embedder,
                reranker=reranker,
            )
            for cit in cits:
                data = cit.model_dump()
                cid = str(data["chunk_id"])
                existing = deduped.get(cid)
                if existing is None or float(str(data["score"])) > float(str(existing["score"])):
                    deduped[cid] = data

        sorted_cits = sorted(
            deduped.values(),
            key=lambda item: float(str(item["score"])),
            reverse=True,
        )[:10]

        if include_web_search:
            web_results = await get_web_search_provider().search(state["query"], max_results=3)
            for item in web_results:
                sorted_cits.append(
                    {
                        "index": 0,
                        "chunk_id": f"web-{len(sorted_cits) + 1}",
                        "document_id": item.url or "web",
                        "document_title": item.title,
                        "collection_id": "web",
                        "collection_name": "Web Search (DuckDuckGo)",
                        "page_number": 1,
                        "section_title": item.url,
                        "score": 0.5,
                        "excerpt": item.snippet,
                    }
                )

        for idx, cit in enumerate(sorted_cits, start=1):
            cit["index"] = idx

        return {"citations": sorted_cits}

    async def analyze_gaps(state: ResearchState) -> ResearchState:
        if on_stage:
            await on_stage(ResearchJobStatus.ANALYZING, 75, None)

        citations = state.get("citations", [])
        findings: list[dict[str, object]] = []
        for cit in citations[:6]:
            excerpt = " ".join(str(cit.get("excerpt", "")).split())
            claim = excerpt[:240].rstrip() + ("..." if len(excerpt) > 240 else "")
            score = float(str(cit.get("score", 0.0)))
            findings.append(
                {
                    "claim": claim,
                    "citation_index": cit["index"],
                    "source": f"{cit['document_title']} (p.{cit['page_number']})",
                    "confidence": "High" if score >= 0.45 else "Medium",
                }
            )

        conflicts = _detect_conflicts(citations)
        if not citations:
            conflicts.append("No matching evidence found in authorized collections.")

        return {"findings": findings, "conflicts": conflicts}

    async def synthesize_report(state: ResearchState) -> ResearchState:
        if on_stage:
            await on_stage(ResearchJobStatus.SYNTHESIZING, 90, None)

        query = state["query"]
        sub_queries = state.get("sub_queries", [])
        citations = state.get("citations", [])
        findings = state.get("findings", [])
        conflicts = state.get("conflicts", [])

        if isinstance(llm_backend, GroundedFallbackLLMProvider):
            summary = (
                f"Cross-document investigation across {len(citations)} authorized source excerpt(s) "
                f"covering {len(sub_queries)} analytical sub-questions."
                if citations
                else "No authorized documents matched the research query."
            )
        else:
            context_block = "\n".join(
                f"[{c['index']}] {c['document_title']} (p.{c['page_number']}): {c['excerpt']}"
                for c in citations
            )
            summary = await llm_backend.generate(
                "Write a concise executive summary (2-4 sentences) grounded strictly in the "
                "numbered sources below, citing sources inline like [1].",
                f"Question: {query}\n\nSources:\n{context_block}",
            )

        lines: list[str] = [
            f"# Research Report: {query}",
            "",
            "## Executive Summary",
            summary,
            "",
            "## Sub-Questions Investigated",
        ]
        for sq in sub_queries:
            lines.append(f"- {sq}")

        lines.extend(["", "## Key Findings"])
        if findings:
            for item in findings:
                lines.append(
                    f"- {item['claim']} [{item['citation_index']}] "
                    f"*(Confidence: {item['confidence']})*"
                )
        else:
            lines.append("- No verifiable findings retrieved.")

        lines.extend(["", "## Gaps & Potential Conflicts"])
        if conflicts:
            for conflict in conflicts:
                lines.append(f"- {conflict}")
        else:
            lines.append("- No direct numeric or policy conflicts detected across retrieved sources.")

        lines.extend(["", "## References"])
        for cit in citations:
            lines.append(
                f"[{cit['index']}] **{cit['document_title']}** "
                f"({cit['collection_name']}, p.{cit['page_number']}, {cit['section_title']})"
            )

        return {"report_markdown": "\n".join(lines)}

    graph = StateGraph(ResearchState)
    graph.add_node("plan_queries", plan_queries)
    graph.add_node("gather_evidence", gather_evidence)
    graph.add_node("analyze_gaps", analyze_gaps)
    graph.add_node("synthesize_report", synthesize_report)

    graph.add_edge(START, "plan_queries")
    graph.add_edge("plan_queries", "gather_evidence")
    graph.add_edge("gather_evidence", "analyze_gaps")
    graph.add_edge("analyze_gaps", "synthesize_report")
    graph.add_edge("synthesize_report", END)

    return graph.compile()
