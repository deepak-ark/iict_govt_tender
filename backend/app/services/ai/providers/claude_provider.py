import json
import re
import time

import httpx

from app.core.config import settings
from app.core.exceptions import AIProviderError
from app.services.ai.base import AICompletionResult, AIProvider

_FENCE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.IGNORECASE)


def extract_json(text: str) -> str:
    """Claude may wrap the JSON object in a code fence or add a sentence around it; the gateway needs bare JSON."""
    cleaned = _FENCE.sub("", text.strip())
    try:
        json.loads(cleaned)
        return cleaned
    except ValueError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start != -1 and end > start:
            return cleaned[start : end + 1]
        return cleaned


class ClaudeProvider(AIProvider):
    """Anthropic adapter behind the same gateway interface. Selected with AI_PROVIDER=claude and an ANTHROPIC_API_KEY;
    the model comes from ANTHROPIC_MODEL (e.g. claude-sonnet-5-5)."""

    code = "claude"

    def __init__(self):
        self.api_key = settings.ANTHROPIC_API_KEY
        self.model = settings.ANTHROPIC_MODEL
        self.timeout = settings.AI_REQUEST_TIMEOUT_SECONDS

    def complete_json(self, system_prompt: str, user_prompt: str, *, max_tokens: int = 2048) -> AICompletionResult:
        if not self.api_key:
            raise AIProviderError("ANTHROPIC_API_KEY is not configured")

        started = time.monotonic()
        try:
            response = httpx.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": self.api_key,
                    "anthropic-version": "2023-06-01",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.model,
                    # The model may spend part of this budget on reasoning before it answers, so a small cap can cut the
                    # JSON off mid-way. Ask for headroom; the answer itself stays as short as the prompt asks.
                    "max_tokens": min(max(max_tokens * 4, max_tokens + 2500), 8000),
                    "system": system_prompt + "\nRespond with a single JSON object only, with no text before or after it.",
                    "messages": [{"role": "user", "content": user_prompt}],
                },
                timeout=self.timeout,
            )
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            detail = exc.response.text[:300]
            raise AIProviderError(f"Claude request failed ({exc.response.status_code}): {detail}") from exc
        except httpx.HTTPError as exc:
            raise AIProviderError(f"Claude request failed: {exc}") from exc

        duration_ms = int((time.monotonic() - started) * 1000)
        payload = response.json()
        text = "".join(block.get("text", "") for block in payload.get("content", []) if block.get("type") == "text")
        if payload.get("stop_reason") == "max_tokens":
            raise AIProviderError("Claude ran out of tokens before finishing its answer")  # the gateway retries this
        if not text:
            raise AIProviderError("Claude returned no text content")
        return AICompletionResult(
            content=extract_json(text), provider=self.code, model=self.model,
            duration_ms=duration_ms, raw_usage=payload.get("usage"),
        )
