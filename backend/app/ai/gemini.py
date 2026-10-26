"""Gemini API provider. Used only when LLM_PROVIDER=gemini is set explicitly."""

import time
from typing import Any

import httpx

from app.ai.base import LLMError, LLMResponse, LLMUnavailableError, ProviderStatus

_API_ROOT = "https://generativelanguage.googleapis.com/v1beta"


class GeminiProvider:
    provider = "gemini"

    def __init__(
        self,
        *,
        api_key: str | None,
        model: str,
        timeout_seconds: float,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.model = model
        self._api_key = api_key.strip() if api_key else None
        self._timeout = timeout_seconds
        self._transport = transport

    def _client(self, timeout: float) -> httpx.AsyncClient:
        headers = {"x-goog-api-key": self._api_key} if self._api_key else {}
        return httpx.AsyncClient(
            base_url=_API_ROOT,
            timeout=httpx.Timeout(timeout, connect=5.0),
            headers=headers,
            transport=self._transport,
        )

    async def generate_json(
        self, *, system: str, prompt: str, schema: dict[str, Any], max_tokens: int = 700,
    ) -> LLMResponse:
        if not self._api_key:
            raise LLMUnavailableError("GEMINI_API_KEY is not set.")
        payload = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0,
                "maxOutputTokens": max_tokens,
                "responseMimeType": "application/json",
                "responseSchema": schema,
            },
        }
        started = time.monotonic()
        try:
            async with self._client(self._timeout) as client:
                response = await client.post(f"/models/{self.model}:generateContent", json=payload)
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            raise LLMUnavailableError("The Gemini API is not reachable.") from exc
        except httpx.TimeoutException as exc:
            raise LLMError("The model did not answer within the time limit.") from exc
        except httpx.HTTPError as exc:
            raise LLMUnavailableError("Request to the Gemini API failed.") from exc
        latency_ms = int((time.monotonic() - started) * 1000)
        if response.status_code in (401, 403):
            raise LLMError("Gemini rejected the API key.")
        if response.status_code == 404:
            raise LLMUnavailableError(f"Gemini model '{self.model}' is not available.")
        if response.status_code >= 400:
            raise LLMError(f"Gemini returned HTTP {response.status_code}.")
        try:
            body = response.json()
            text = body["candidates"][0]["content"]["parts"][0]["text"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMError("Gemini returned an unexpected response body.") from exc
        if not isinstance(text, str) or not text.strip():
            raise LLMError("The model returned an empty answer.")
        usage = body.get("usageMetadata") if isinstance(body, dict) else None
        prompt_tokens = usage.get("promptTokenCount") if isinstance(usage, dict) else None
        output_tokens = usage.get("candidatesTokenCount") if isinstance(usage, dict) else None
        return LLMResponse(
            text=text,
            latency_ms=latency_ms,
            prompt_tokens=prompt_tokens if isinstance(prompt_tokens, int) else None,
            output_tokens=output_tokens if isinstance(output_tokens, int) else None,
        )

    async def status(self) -> ProviderStatus:
        if not self._api_key:
            return ProviderStatus(
                self.provider, self.model, reachable=False, model_available=False,
                detail="GEMINI_API_KEY is not set.",
            )
        try:
            async with self._client(5.0) as client:
                response = await client.get("/models")
        except httpx.HTTPError:
            return ProviderStatus(
                self.provider, self.model, reachable=False, model_available=False,
                detail="The Gemini API is not reachable.",
            )
        if response.status_code in (401, 403):
            return ProviderStatus(
                self.provider, self.model, reachable=True, model_available=False,
                detail="Gemini rejected the API key.",
            )
        if response.status_code >= 400:
            return ProviderStatus(
                self.provider, self.model, reachable=False, model_available=False,
                detail=f"Gemini returned HTTP {response.status_code}.",
            )
        try:
            names = {
                str(row.get("name", "")).removeprefix("models/")
                for row in response.json().get("models", [])
                if isinstance(row, dict)
            }
        except ValueError:
            return ProviderStatus(
                self.provider, self.model, reachable=True, model_available=False,
                detail="Gemini returned an unexpected model list.",
            )
        available = self.model in names
        return ProviderStatus(
            self.provider,
            self.model,
            reachable=True,
            model_available=available,
            detail=None if available else f"Model '{self.model}' is not enabled for this key.",
        )
