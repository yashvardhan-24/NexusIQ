from fastapi import APIRouter

from app.api.v1.agents import router as agents_router
from app.api.v1.auth import router as auth_router
from app.api.v1.collections import router as collections_router
from app.api.v1.documents import router as documents_router
from app.api.v1.health import router as health_router
from app.api.v1.knowledge import router as knowledge_router
from app.api.v1.modules import router as platform_router
from app.api.v1.org import router as org_router
from app.api.v1.research import router as research_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router)
api_v1_router.include_router(platform_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(org_router)
api_v1_router.include_router(collections_router)
api_v1_router.include_router(documents_router)
api_v1_router.include_router(knowledge_router)
api_v1_router.include_router(research_router)
api_v1_router.include_router(agents_router)
