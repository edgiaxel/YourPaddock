"""Model-provider status. Selection is explicit: this never silently switches providers."""

from fastapi import APIRouter, Depends, Request

from app.ai.base import LLMProvider
from app.core.config import Settings, get_settings
from app.schemas.news import AIStatusResponse
from app.services.news_service import disabled_ai_status

router = APIRouter(prefix="/ai")


def get_llm_provider_optional(request: Request) -> LLMProvider | None:
    return getattr(request.app.state, "llm_provider", None)


@router.get("/status", response_model=AIStatusResponse)
async def ai_status(
    provider: LLMProvider | None = Depends(get_llm_provider_optional),
    settings: Settings = Depends(get_settings),
) -> AIStatusResponse:
    """Whether the configured model is reachable. Does not start a generation."""
    if provider is None:
        return disabled_ai_status(settings)
    status = await provider.status()
    return AIStatusResponse(
        provider=status.provider,
        model=status.model,
        enabled=True,
        reachable=status.reachable,
        model_available=status.model_available,
        detail=status.detail,
        runs_locally=status.provider == "ollama",
    )
