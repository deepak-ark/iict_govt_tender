from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class AICompletionResult:
    content: str
    provider: str
    model: str
    duration_ms: int
    raw_usage: dict | None = None


class AIProvider(ABC):
    """Every concrete provider (DeepSeek, OpenAI, Claude, ...) implements this
    single method. Nothing in app/services or app/api ever imports a provider
    SDK directly — only app.services.ai.gateway.get_provider() does, and it
    returns this interface. Swapping providers is a config change
    (AI_PROVIDER env var / ai_provider_configs row), never a code change."""

    code: str

    @abstractmethod
    def complete_json(self, system_prompt: str, user_prompt: str, *, max_tokens: int = 2048) -> AICompletionResult:
        """Send a prompt, get back a JSON-formatted string in `.content`.
        Callers are responsible for json.loads-ing and validating the result —
        the gateway does not assume a schema."""
        raise NotImplementedError
