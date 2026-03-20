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
    providers = {
        tier: [FakeProvider(name="missing", available=False)]
        for tier in TaskTier
    }
    router = LLMRouter(providers=cast(dict[TaskTier, list[ChatProvider]], providers))

    with pytest.raises(RuntimeError):
        await router.complete(TaskTier.EXTRACT, [{"role": "user", "content": "hello"}])
