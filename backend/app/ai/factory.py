from app.ai.base import LLMProvider
from app.ai.gemini import GeminiProvider
from app.ai.ollama import OllamaProvider
from app.core.config import Settings


def build_llm_provider(settings: Settings) -> LLMProvider | None:
    """The explicitly configured provider, or None when model features are disabled.

    A missing key or an unreachable server does not select a different provider.
    """
    if settings.llm_provider == "ollama":
        return OllamaProvider(
            base_url=settings.ollama_base_url,
            model=settings.ollama_model,
            timeout_seconds=settings.llm_timeout_seconds,
            num_ctx=settings.llm_num_ctx,
        )
    if settings.llm_provider == "gemini":
        key = settings.gemini_api_key.get_secret_value() if settings.gemini_api_key else None
        return GeminiProvider(
            api_key=key,
            model=settings.gemini_model,
            timeout_seconds=settings.llm_timeout_seconds,
        )
    return None
