from __future__ import annotations

from collections.abc import Sequence
from typing import Any, cast

import httpx

from app.core.llm_types import BaseChatProvider, ProviderResult


class GroqChatProvider(BaseChatProvider):
    def __init__(self, *, api_key: str | None, model: str) -> None:
        super().__init__(name="groq", model=model)
        self.api_key = api_key

    def available(self) -> bool:
        return bool(self.api_key)

    async def complete(
        self,
        messages: Sequence[dict[str, str]],
        *,
        schema: dict[str, Any] | None = None,
    ) -> ProviderResult:
        from groq import AsyncGroq

        client = AsyncGroq(api_key=self.api_key)
        request_kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": cast(Any, self.json_messages(messages, schema)),
            "temperature": 0,
        }
        if schema is not None:
            request_kwargs["response_format"] = {"type": "json_object"}

        response = await client.chat.completions.create(
            **request_kwargs,
        )
        output_text = response.choices[0].message.content or ""
        return ProviderResult(
            provider=self.name,
            model=self.model,
            output_text=output_text,
            raw_output=response.model_dump(),
        )


class AnthropicChatProvider(BaseChatProvider):
    def __init__(self, *, api_key: str | None, model: str) -> None:
        super().__init__(name="anthropic", model=model)
        self.api_key = api_key

    def available(self) -> bool:
        return bool(self.api_key)

    async def complete(
        self,
        messages: Sequence[dict[str, str]],
        *,
        schema: dict[str, Any] | None = None,
    ) -> ProviderResult:
        from anthropic import AsyncAnthropic

        client = AsyncAnthropic(api_key=self.api_key)
        request_messages = self.json_messages(messages, schema)
        system_text = "\n".join(
            message["content"] for message in request_messages if message["role"] == "system"
        )
        conversation: list[dict[str, str]] = [
            {"role": message["role"], "content": message["content"]}
            for message in request_messages
            if message["role"] != "system"
        ]
        response = cast(
            Any,
            await client.messages.create(
                model=self.model,
                max_tokens=1500,
                system=cast(Any, system_text or None),
                messages=cast(Any, conversation),
            ),
        )
        output_text = "".join(
            text
            for block in cast(Sequence[Any], response.content)
            if isinstance((text := getattr(block, "text", None)), str)
        )
        return ProviderResult(
            provider=self.name,
            model=self.model,
            output_text=output_text,
            raw_output=cast(dict[str, Any], response.model_dump()),
        )


class OpenAIChatProvider(BaseChatProvider):
    def __init__(self, *, api_key: str | None, model: str) -> None:
        super().__init__(name="openai", model=model)
        self.api_key = api_key

    def available(self) -> bool:
        return bool(self.api_key)

    async def complete(
        self,
        messages: Sequence[dict[str, str]],
        *,
        schema: dict[str, Any] | None = None,
    ) -> ProviderResult:
        from openai import AsyncOpenAI

        client = AsyncOpenAI(api_key=self.api_key)
        request_kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": cast(Any, self.json_messages(messages, schema)),
            "temperature": 0,
        }
        if schema is not None:
            request_kwargs["response_format"] = {"type": "json_object"}

        response = await client.chat.completions.create(**request_kwargs)
        output_text = response.choices[0].message.content or ""
        return ProviderResult(
            provider=self.name,
            model=self.model,
            output_text=output_text,
            raw_output=response.model_dump(),
        )


class GeminiChatProvider(BaseChatProvider):
    def __init__(self, *, api_key: str | None, model: str) -> None:
        super().__init__(name="gemini", model=model)
        self.api_key = api_key

    def available(self) -> bool:
        return bool(self.api_key)

    @staticmethod
    def _to_payload(
        messages: Sequence[dict[str, str]],
        schema: dict[str, Any] | None,
    ) -> dict[str, Any]:
        system_text = "\n".join(
            message["content"] for message in messages if message.get("role") == "system"
        )
        contents: list[dict[str, Any]] = []
        for message in messages:
            role = message.get("role")
            if role == "system":
                continue
            contents.append(
                {
                    "role": "model" if role == "assistant" else "user",
                    "parts": [{"text": message["content"]}],
                }
            )

        payload: dict[str, Any] = {"contents": contents}
        if system_text:
            payload["system_instruction"] = {"parts": [{"text": system_text}]}

        generation_config: dict[str, Any] = {}
        if schema is not None:
            generation_config["responseMimeType"] = "application/json"
            generation_config["responseJsonSchema"] = schema
        if generation_config:
            payload["generationConfig"] = generation_config
        return payload

    async def complete(
        self,
        messages: Sequence[dict[str, str]],
        *,
        schema: dict[str, Any] | None = None,
    ) -> ProviderResult:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(
                url,
                headers={
                    "x-goog-api-key": self.api_key or "",
                    "Content-Type": "application/json",
                },
                json=self._to_payload(messages, schema),
            )
            response.raise_for_status()
            data = response.json()

        parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
        output_text = "".join(part.get("text", "") for part in parts if isinstance(part, dict))
        return ProviderResult(
            provider=self.name,
            model=self.model,
            output_text=output_text,
            raw_output=data,
        )


class OllamaChatProvider(BaseChatProvider):
    def __init__(self, *, base_url: str | None, model: str) -> None:
        super().__init__(name="ollama", model=model)
        self.base_url = base_url

    def available(self) -> bool:
        return bool(self.base_url)

    async def complete(
        self,
        messages: Sequence[dict[str, str]],
        *,
        schema: dict[str, Any] | None = None,
    ) -> ProviderResult:
        from ollama import AsyncClient

        client = AsyncClient(host=self.base_url)
        response = await client.chat(
            model=self.model,
            messages=self.json_messages(messages, schema),
            options={"temperature": 0},
        )
        return ProviderResult(
            provider=self.name,
            model=self.model,
            output_text=response["message"]["content"],
            raw_output=dict(response),
        )
