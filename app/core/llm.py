from __future__ import annotations

import json
from typing import Any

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


class LLMRouter:
    def __init__(
        self,
        settings: Settings | None = None,
        *,
        providers: dict[TaskTier, list[ChatProvider]] | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.providers = providers or _default_providers(self.settings)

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
            except Exception as exc:  # pragma: no cover
                message = f"{provider.name} failed: {exc}"
                logger.warning("llm_provider_failed", tier=tier.value, error=message)
                errors.append(message)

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
