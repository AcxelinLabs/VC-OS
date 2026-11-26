from fastapi import APIRouter

from app.api.agents import router as agents_router
from app.api.workflows import router as workflows_router

router = APIRouter()
router.include_router(workflows_router, tags=["workflows"])
router.include_router(agents_router, tags=["agents"])
