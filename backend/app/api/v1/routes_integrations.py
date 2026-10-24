"""Which optional partners are configured. Values are booleans; secrets are never returned."""

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.integrations.sentry import capture_test_event, init_sentry

router = APIRouter(prefix="/integrations")


def _configured(settings: Settings) -> dict:
    return {
        "sentry": settings.sentry_dsn is not None,
        "serpapi": settings.serpapi_api_key is not None,
        "browserbase_search": settings.browserbase_api_key is not None,
        "browserbase_sessions": bool(settings.browserbase_api_key and settings.browserbase_project_id),
    }


@router.get("/status")
async def integration_status(settings: Settings = Depends(get_settings)) -> dict:
    return {"integrations": _configured(settings)}


@router.post("/sentry-test")
async def sentry_test(settings: Settings = Depends(get_settings)) -> dict:
    """Development-only connectivity check. Disabled in production."""
    if settings.app_env == "production":
        raise AppError(404, "not_found", "Not found.")
    enabled = init_sentry(settings)
    if not enabled:
        return {"configured": False, "detail": "SENTRY_DSN is not set."}
    event_id = capture_test_event()
    if not event_id:
        return {"configured": True, "delivered": False, "detail": "Sentry did not accept the test event."}
    return {"configured": True, "delivered": True, "event_id": event_id}
