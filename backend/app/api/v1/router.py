from fastapi import APIRouter

from app.api.v1.routes_health import router as health_router
from app.api.v1.routes_refresh import router as refresh_router
from app.api.v1.routes_sources import router as sources_router

api_router = APIRouter()
api_router.include_router(health_router, tags=["health"])
api_router.include_router(sources_router, tags=["sources"])
api_router.include_router(refresh_router, tags=["refresh"])
