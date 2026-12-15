import json
from functools import lru_cache

from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.core.config import settings
from app.core.exceptions import AIProviderError
from app.services.ai.base import AICompletionResult, AIProvider
from app.services.ai.providers.claude_provider import ClaudeProvider
from app.services.ai.providers.deepseek import DeepSeekProvider
from app.services.ai.providers.openai_provider import OpenAIProvider

_PROVIDERS: dict[str, type[AIProvider]] = {
    "deepseek": DeepSeekProvider,
    "openai": OpenAIProvider,
    "claude": ClaudeProvider,
}


@lru_cache
def get_provider(provider_code: str | None = None) -> AIProvider:
    """The one place in the codebase that knows a concrete provider exists.
    Everything else calls AIGateway.complete_json()."""
    code = provider_code or settings.AI_PROVIDER
    provider_cls = _PROVIDERS.get(code)
    if provider_cls is None:
        raise AIProviderError(f"Unknown AI provider '{code}'. Configured providers: {list(_PROVIDERS)}")
    return provider_cls()


class AIGateway:
    """Provider-agnostic entry point used by every AI service (resume
    extraction, job extraction, job matching, portfolio generation).
    Retries transient failures; never returns malformed JSON silently."""

    def __init__(self, provider_code: str | None = None):
        self.provider = get_provider(provider_code)

    @retry(
        reraise=True,
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=20),
        retry=retry_if_exception_type(AIProviderError),
    )
    def complete_json(self, system_prompt: str, user_prompt: str, *, max_tokens: int = 2048) -> dict:
        result: AICompletionResult = self.provider.complete_json(system_prompt, user_prompt, max_tokens=max_tokens)
        try:
            return json.loads(result.content)
        except json.JSONDecodeError as exc:
            raise AIProviderError(f"Provider '{self.provider.code}' returned non-JSON content") from exc

    def complete_json_with_meta(self, system_prompt: str, user_prompt: str, *, max_tokens: int = 2048):
        """Same as complete_json but also returns provider/model/duration —
        for callers that need to log an ai_jobs row."""
        result: AICompletionResult = self.provider.complete_json(system_prompt, user_prompt, max_tokens=max_tokens)
        try:
            data = json.loads(result.content)
        except json.JSONDecodeError as exc:
            raise AIProviderError(f"Provider '{self.provider.code}' returned non-JSON content") from exc
        return data, result
