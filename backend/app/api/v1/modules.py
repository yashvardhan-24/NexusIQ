from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(prefix="/platform", tags=["platform"])


class ModuleDescriptor(BaseModel):
    id: str
    name: str
    milestone: str
    status: str
    description: str


class PlatformOverviewResponse(BaseModel):
    platform_name: str
    version: str
    modules: list[ModuleDescriptor]


PLATFORM_MODULES: list[ModuleDescriptor] = [
    ModuleDescriptor(
        id="knowledge-ai",
        name="Knowledge AI",
        milestone="M4-M5",
        status="scaffolded",
        description="Permission-scoped document ingestion, hybrid retrieval, reranking, and cited Q&A.",
    ),
    ModuleDescriptor(
        id="research-ai",
        name="Research AI",
        milestone="M6",
        status="scaffolded",
        description="Multi-step LangGraph evidence gathering, conflict checks, and report synthesis.",
    ),
    ModuleDescriptor(
        id="agent-studio",
        name="Agent Studio",
        milestone="M7",
        status="scaffolded",
        description="Declarative enterprise agents, sandboxed tools, and step-level execution traces.",
    ),
    ModuleDescriptor(
        id="admin-org",
        name="Admin & Organization",
        milestone="M3/M8",
        status="scaffolded",
        description="Multi-tenant RBAC, collection ACLs, audit logs, usage analytics, and integrations.",
    ),
]


@router.get("/overview", response_model=PlatformOverviewResponse)
async def get_platform_overview() -> PlatformOverviewResponse:
    """Return high-level platform module status for the M2 application shell."""
    return PlatformOverviewResponse(
        platform_name="Enterprise Knowledge & Research Intelligence Platform",
        version="0.1.0",
        modules=PLATFORM_MODULES,
    )
