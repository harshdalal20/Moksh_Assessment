"""API v1 router registry."""

from fastapi import APIRouter

from app.api.ai import router as ai_router
from app.api.corrections import router as corrections_router
from app.api.dashboard import router as dashboard_router
from app.api.dataset import router as dataset_router
from app.api.drawings import router as drawings_router
from app.api.health import router as health_router
from app.api.jobs import router as jobs_router
from app.api.objects import router as objects_router
from app.api.revisions import router as revisions_router
from app.api.supplementary import router as supplementary_router

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health_router)
api_router.include_router(ai_router)
api_router.include_router(jobs_router)
api_router.include_router(dataset_router)
api_router.include_router(drawings_router)
api_router.include_router(objects_router)
api_router.include_router(revisions_router)
api_router.include_router(corrections_router)
api_router.include_router(supplementary_router)
api_router.include_router(dashboard_router)
