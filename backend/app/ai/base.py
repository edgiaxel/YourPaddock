"""The small provider-neutral LLM interface used by domain code.

Domain code depends on :class:`LLMProvider` and :class:`LLMResponse` only, never on a
provider's own response objects, so providers stay replaceable.
"""

from dataclasses import dataclass
from typing import Any, Protocol


class LLMError(Exception):
    """The provider answered, but not usefully (bad status, malformed body, empty output)."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class LLMUnavailableError(LLMError):
    """The provider could not be reached or the configured model is not available.

    Callers should stop issuing further requests in the same run instead of retrying per item.
    """


@dataclass(frozen=True)
class LLMResponse:
    text: str
    latency_ms: int
    prompt_tokens: int | None = None
    output_tokens: int | None = None


@dataclass(frozen=True)
class ProviderStatus:
    provider: str
    model: str
    reachable: bool
    model_available: bool
    # Safe to show in the UI: no URLs with credentials, no keys.
    detail: str | None = None


class LLMProvider(Protocol):
    provider: str
    model: str

    async def generate_json(
        self, *, system: str, prompt: str, schema: dict[str, Any], max_tokens: int = 700,
    ) -> LLMResponse:
        """Return model text constrained (where supported) to ``schema``. Raises ``LLMError``."""
        ...

    async def status(self) -> ProviderStatus: ...
