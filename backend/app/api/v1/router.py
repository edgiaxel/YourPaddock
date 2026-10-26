from fastapi import APIRouter

from app.api.v1.routes_ai import router as ai_router
from app.api.v1.routes_ask import router as ask_router
from app.api.v1.routes_health import router as health_router
from app.api.v1.routes_integrations import router as integrations_router
from app.api.v1.routes_news import router as news_router
from app.api.v1.routes_overview import router as overview_router
from app.api.v1.routes_races import router as races_router
from app.api.v1.routes_refresh import router as refresh_router
from app.api.v1.routes_sources import router as sources_router
from app.api.v1.routes_standings import router as standings_router
from app.api.v1.routes_trends import router as trends_router

api_router = APIRouter()
api_router.include_router(health_router, tags=["health"])
api_router.include_router(integrations_router, tags=["integrations"])
api_router.include_router(overview_router, tags=["overview"])
api_router.include_router(news_router, tags=["news"])
api_router.include_router(races_router, tags=["races"])
api_router.include_router(standings_router, tags=["standings"])
api_router.include_router(trends_router, tags=["trends"])
api_router.include_router(sources_router, tags=["sources"])
api_router.include_router(refresh_router, tags=["refresh"])
api_router.include_router(ai_router, tags=["ai"])
api_router.include_router(ask_router, tags=["ask"])
