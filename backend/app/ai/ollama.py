"""Local Gemma (or any installed model) through Ollama's HTTP API."""

import time
from typing import Any

import httpx

from app.ai.base import LLMError, LLMResponse, LLMUnavailableError, ProviderStatus


class OllamaProvider:
    provider = "ollama"

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        timeout_seconds: float,
        num_ctx: int = 4096,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.model = model
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_seconds
        self._num_ctx = num_ctx
        self._transport = transport

    def _client(self, timeout: float) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=self._base_url,
            timeout=httpx.Timeout(timeout, connect=5.0),
            transport=self._transport,
        )

    async def generate_json(
        self, *, system: str, prompt: str, schema: dict[str, Any], max_tokens: int = 700,
    ) -> LLMResponse:
        payload = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            "format": schema,  # Ollama structured outputs: constrains decoding to this JSON schema
            "stream": False,
            "keep_alive": "10m",
            "options": {"temperature": 0, "num_ctx": self._num_ctx, "num_predict": max_tokens},
        }
        started = time.monotonic()
        try:
            async with self._client(self._timeout) as client:
                response = await client.post("/api/chat", json=payload)
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            raise LLMUnavailableError("The local model server (Ollama) is not reachable.") from exc
        except httpx.TimeoutException as exc:
            raise LLMError("The model did not answer within the time limit.") from exc
        except httpx.HTTPError as exc:
            raise LLMUnavailableError("Request to the local model server failed.") from exc
        latency_ms = int((time.monotonic() - started) * 1000)

        if response.status_code == 404:
            raise LLMUnavailableError(f"Model '{self.model}' is not installed in Ollama (run: ollama pull {self.model}).")
        if response.status_code >= 400:
            raise LLMError(f"Ollama returned HTTP {response.status_code}.")
        try:
            body = response.json()
            text = body["message"]["content"]
        except (ValueError, KeyError, TypeError) as exc:
            raise LLMError("Ollama returned an unexpected response body.") from exc
        if not isinstance(text, str) or not text.strip():
            raise LLMError("The model returned an empty answer.")
        return LLMResponse(
            text=text,
            latency_ms=latency_ms,
            prompt_tokens=body.get("prompt_eval_count"),
            output_tokens=body.get("eval_count"),
        )

    async def status(self) -> ProviderStatus:
        try:
            async with self._client(3.0) as client:
                response = await client.get("/api/tags")
            response.raise_for_status()
            names = {m.get("name") for m in response.json().get("models", []) if isinstance(m, dict)}
        except (httpx.HTTPError, ValueError, AttributeError):
            return ProviderStatus(self.provider, self.model, reachable=False, model_available=False,
                                  detail="Ollama is not reachable at the configured URL.")
        available = self.model in names or f"{self.model}:latest" in names
        detail = None if available else f"Model '{self.model}' is not installed (ollama pull {self.model})."
        return ProviderStatus(self.provider, self.model, reachable=True, model_available=available, detail=detail)
