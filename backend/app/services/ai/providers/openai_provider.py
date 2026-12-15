import time

import httpx

from app.core.config import settings
from app.core.exceptions import AIProviderError
from app.services.ai.base import AICompletionResult, AIProvider


class OpenAIProvider(AIProvider):
    """Second adapter behind the same gateway interface — proves the
    provider-agnostic contract, not just documents it. Not the default
    for MVP (DeepSeek is), but selectable via AI_PROVIDER=openai."""

    code = "openai"

    def __init__(self):
        self.api_key = settings.OPENAI_API_KEY
        self.model = settings.OPENAI_MODEL
        self.timeout = settings.AI_REQUEST_TIMEOUT_SECONDS

    def complete_json(self, system_prompt: str, user_prompt: str, *, max_tokens: int = 2048) -> AICompletionResult:
        if not self.api_key:
            raise AIProviderError("OPENAI_API_KEY is not configured")

        started = time.monotonic()
        try:
            response = httpx.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                json={
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "max_tokens": max_tokens,
                    "temperature": 0.2,
                    "response_format": {"type": "json_object"},
                },
                timeout=self.timeout,
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise AIProviderError(f"OpenAI request failed: {exc}") from exc

        duration_ms = int((time.monotonic() - started) * 1000)
        payload = response.json()
        content = payload["choices"][0]["message"]["content"]
        return AICompletionResult(
            content=content, provider=self.code, model=self.model,
            duration_ms=duration_ms, raw_usage=payload.get("usage"),
        )
