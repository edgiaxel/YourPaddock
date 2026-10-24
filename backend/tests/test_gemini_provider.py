"""Gemini is constructed only when selected, and failures never reveal the API key."""

import httpx
import pytest

from app.ai.factory import build_llm_provider
from app.ai.gemini import GeminiProvider
from app.ai.ollama import OllamaProvider
from app.core.config import Settings
from tests.support import make_settings


def test_factory_does_not_select_gemini_unless_configured():
    assert build_llm_provider(make_settings(llm_provider="none")) is None
    assert isinstance(build_llm_provider(make_settings(llm_provider="ollama")), OllamaProvider)
    gemini = build_llm_provider(make_settings(llm_provider="gemini"))
    assert isinstance(gemini, GeminiProvider)
    assert not isinstance(gemini, OllamaProvider)


@pytest.mark.asyncio
async def test_missing_key_is_reported_without_calling_the_network():
    provider = GeminiProvider(api_key=None, model="gemini-2.5-flash", timeout_seconds=5)
    status = await provider.status()
    assert status.reachable is False
    assert "GEMINI_API_KEY" in (status.detail or "")


@pytest.mark.asyncio
async def test_rejected_key_message_does_not_include_the_secret():
    secret = "super-secret-gemini-key"

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["x-goog-api-key"] == secret
        assert "key=" not in str(request.url)
        return httpx.Response(401, json={"error": {"message": secret}})

    provider = GeminiProvider(
        api_key=secret, model="gemini-2.5-flash", timeout_seconds=5,
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(Exception) as caught:
        await provider.generate_json(system="sys", prompt="hi", schema={"type": "object"})
    assert secret not in str(caught.value)
    assert "rejected the API key" in str(caught.value)


def test_settings_blank_gemini_key_is_unset():
    settings = Settings(_env_file=None, gemini_api_key="  ")
    assert settings.gemini_api_key is None
