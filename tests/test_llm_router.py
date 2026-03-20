from collections.abc import Sequence
from typing import Any, cast

import pytest
from pydantic import BaseModel

from app.core.llm import ChatProvider, LLMRouter, ProviderResult, TaskTier


class ReplySchema(BaseModel):
    answer: str


class FakeProvider:
    def __init__(
        self,
        *,
        name: str,
        output_text: str = "",
        available: bool = True,
        raises: Exception | None = None,
    ) -> None:
        self.name = name
        self.model = f"{name}-model"
        self._output_text = output_text
        self._available = available
        self._raises = raises

    def available(self) -> bool:
        return self._available

    async def complete(
        self,
        messages: Sequence[dict[str, str]],
        *,
        schema: dict[str, Any] | None = None,
    ) -> ProviderResult:
        del messages, schema
        if self._raises is not None:
            raise self._raises
        return ProviderResult(provider=self.name, model=self.model, output_text=self._output_text)


class FakeRateLimitError(RuntimeError):
    def __init__(self, message: str = "429 Too Many Requests") -> None:
        super().__init__(message)
        self.status_code = 429


class CountingProvider(FakeProvider):
    def __init__(
        self,
        *,
        name: str,
        output_text: str = "",
        raises: Exception | None = None,
    ) -> None:
        super().__init__(name=name, output_text=output_text, raises=raises)
        self.call_count = 0

    async def complete(
        self,
        messages: Sequence[dict[str, str]],
        *,
        schema: dict[str, Any] | None = None,
    ) -> ProviderResult:
        self.call_count += 1
        return await super().complete(messages, schema=schema)


@pytest.mark.asyncio
async def test_router_falls_back_to_next_provider() -> None:
    providers = {
        tier: [
            FakeProvider(name="broken", raises=RuntimeError("boom")),
            FakeProvider(name="working", output_text='{"answer":"ok"}'),
        ]
        for tier in TaskTier
    }
    router = LLMRouter(providers=cast(dict[TaskTier, list[ChatProvider]], providers))

    result = await router.complete(
        TaskTier.REASON,
        [{"role": "user", "content": "hello"}],
        response_schema=ReplySchema,
    )

    assert result["answer"] == "ok"
    assert result["_meta"]["provider"] == "working"


@pytest.mark.asyncio
async def test_router_errors_when_no_provider_succeeds() -> None:
    providers = {tier: [FakeProvider(name="missing", available=False)] for tier in TaskTier}
    router = LLMRouter(providers=cast(dict[TaskTier, list[ChatProvider]], providers))

    with pytest.raises(RuntimeError):
        await router.complete(TaskTier.EXTRACT, [{"role": "user", "content": "hello"}])


@pytest.mark.asyncio
async def test_router_cools_down_rate_limited_provider_between_calls() -> None:
    rate_limited = CountingProvider(name="gemini", raises=FakeRateLimitError())
    fallback = CountingProvider(name="groq", output_text='{"answer":"ok"}')
    providers = {
        tier: [rate_limited, fallback]
        for tier in TaskTier
    }
    router = LLMRouter(
        providers=cast(dict[TaskTier, list[ChatProvider]], providers),
        retry_max_attempts=1,
        rate_limit_cooldown_seconds=60,
    )

    first = await router.complete(
        TaskTier.REASON,
        [{"role": "user", "content": "hello"}],
        response_schema=ReplySchema,
    )
    second = await router.complete(
        TaskTier.REASON,
        [{"role": "user", "content": "hello again"}],
        response_schema=ReplySchema,
    )

    assert first["answer"] == "ok"
    assert second["answer"] == "ok"
    assert rate_limited.call_count == 1
    assert fallback.call_count == 2
