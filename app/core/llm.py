from __future__ import annotations

import asyncio
import json
from time import monotonic
from typing import Any

import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import Settings, get_settings
from app.core.llm_providers import (
    AnthropicChatProvider,
    GeminiChatProvider,
    GroqChatProvider,
    OllamaChatProvider,
    OpenAIChatProvider,
)
from app.core.llm_types import ChatProvider, ProviderResult, TaskTier
from app.core.logging import get_logger

logger = get_logger(component="llm_router")


def _default_providers(settings: Settings) -> dict[TaskTier, list[ChatProvider]]:
    return {
        TaskTier.EXTRACT: [
            GroqChatProvider(api_key=settings.groq_api_key, model=settings.extract_model),
            GeminiChatProvider(api_key=settings.gemini_api_key, model=settings.gemini_model),
            AnthropicChatProvider(
                api_key=settings.anthropic_api_key,
                model=settings.reason_fallback_model,
            ),
            OllamaChatProvider(
                base_url=settings.ollama_base_url,
                model=settings.ollama_chat_model,
            ),
        ],
        TaskTier.REASON: [
            GeminiChatProvider(api_key=settings.gemini_api_key, model=settings.gemini_model),
            GroqChatProvider(api_key=settings.groq_api_key, model=settings.reason_model),
            AnthropicChatProvider(
                api_key=settings.anthropic_api_key,
                model=settings.reason_fallback_model,
            ),
            OllamaChatProvider(
                base_url=settings.ollama_base_url,
                model=settings.ollama_chat_model,
            ),
        ],
        TaskTier.SYNTHESIZE: [
            GeminiChatProvider(api_key=settings.gemini_api_key, model=settings.gemini_model),
            GroqChatProvider(api_key=settings.groq_api_key, model=settings.reason_model),
            AnthropicChatProvider(
                api_key=settings.anthropic_api_key,
                model=settings.synthesize_model,
            ),
            OpenAIChatProvider(
                api_key=settings.openai_api_key,
                model=settings.synthesize_fallback_model,
            ),
            OllamaChatProvider(
                base_url=settings.ollama_base_url,
                model=settings.ollama_chat_model,
            ),
        ],
    }


def _provider_key(provider: ChatProvider) -> str:
    return f"{provider.name}:{provider.model}"


def _error_status_code(exc: Exception) -> int | None:
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code
    status_code = getattr(exc, "status_code", None)
    return status_code if isinstance(status_code, int) else None


def _retry_after_seconds(exc: Exception) -> float | None:
    if not isinstance(exc, httpx.HTTPStatusError):
        return None
    retry_after = exc.response.headers.get("Retry-After")
    if retry_after is None:
        return None
    try:
        return max(float(retry_after), 0.0)
    except ValueError:
        return None


def _is_rate_limit_error(exc: Exception) -> bool:
    if _error_status_code(exc) == 429:
        return True
    return "429" in str(exc) or "rate limit" in str(exc).lower()


class LLMRouter:
    def __init__(
        self,
        settings: Settings | None = None,
        *,
        providers: dict[TaskTier, list[ChatProvider]] | None = None,
        retry_max_attempts: int | None = None,
        rate_limit_cooldown_seconds: int | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.providers = providers or _default_providers(self.settings)
        self.retry_max_attempts = retry_max_attempts or self.settings.llm_retry_max_attempts
        self.rate_limit_cooldown_seconds = (
            rate_limit_cooldown_seconds or self.settings.llm_rate_limit_cooldown_seconds
        )
        self._provider_cooldowns: dict[str, float] = {}

    def _provider_cooling_down(self, provider: ChatProvider) -> bool:
        cooldown_until = self._provider_cooldowns.get(_provider_key(provider))
        return cooldown_until is not None and monotonic() < cooldown_until

    def _cooldown_provider(self, provider: ChatProvider, exc: Exception) -> float:
        cooldown_seconds = _retry_after_seconds(exc) or float(self.rate_limit_cooldown_seconds)
        self._provider_cooldowns[_provider_key(provider)] = monotonic() + cooldown_seconds
        return cooldown_seconds

    async def complete(
        self,
        tier: TaskTier,
        messages: list[dict[str, str]],
        response_schema: type[BaseModel] | None = None,
    ) -> dict[str, Any]:
        schema = response_schema.model_json_schema() if response_schema is not None else None
        errors: list[str] = []

        for provider in self.providers[tier]:
            if not provider.available():
                errors.append(f"{provider.name} unavailable")
                continue
            if self._provider_cooling_down(provider):
                errors.append(f"{provider.name} cooling down")
                continue

            for attempt in range(1, self.retry_max_attempts + 1):
                try:
                    result = await provider.complete(messages, schema=schema)
                    if response_schema is None:
                        return result.model_dump(mode="json")

                    payload = json.loads(result.output_text)
                    validated = response_schema.model_validate(payload)
                    output = validated.model_dump(mode="json")
                    output["_meta"] = {"provider": result.provider, "model": result.model}
                    return output
                except (ValidationError, json.JSONDecodeError) as exc:
                    message = f"{provider.name} returned invalid structured output: {exc}"
                    logger.warning("llm_schema_validation_failed", tier=tier.value, error=message)
                    errors.append(message)
                    break
                except Exception as exc:  # pragma: no cover
                    if _is_rate_limit_error(exc):
                        should_retry = attempt < self.retry_max_attempts
                        retry_after_seconds = _retry_after_seconds(exc)
                        if (
                            should_retry
                            and retry_after_seconds is not None
                            and retry_after_seconds <= 2
                        ):
                            await asyncio.sleep(retry_after_seconds)
                            continue

                        cooldown_seconds = self._cooldown_provider(provider, exc)
                        message = (
                            f"{provider.name} rate limited: {exc}. "
                            f"Cooling down for {cooldown_seconds:.1f}s"
                        )
                        logger.warning("llm_provider_rate_limited", tier=tier.value, error=message)
                        errors.append(message)
                        break

                    message = f"{provider.name} failed: {exc}"
                    logger.warning("llm_provider_failed", tier=tier.value, error=message)
                    errors.append(message)
                    break

        raise RuntimeError(
            f"No provider succeeded for tier '{tier.value}'. Failures: {', '.join(errors)}"
        )


__all__ = [
    "AnthropicChatProvider",
    "ChatProvider",
    "GeminiChatProvider",
    "GroqChatProvider",
    "LLMRouter",
    "OllamaChatProvider",
    "OpenAIChatProvider",
    "ProviderResult",
    "TaskTier",
]
