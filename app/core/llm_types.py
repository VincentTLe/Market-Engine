from __future__ import annotations

import json
from abc import ABC, abstractmethod
from collections.abc import Sequence
from enum import StrEnum
from typing import Any, Protocol

from pydantic import BaseModel, Field


class TaskTier(StrEnum):
    EXTRACT = "extract"
    REASON = "reason"
    SYNTHESIZE = "synthesize"


class ProviderResult(BaseModel):
    provider: str
    model: str
    output_text: str
    raw_output: dict[str, Any] = Field(default_factory=dict)


class ChatProvider(Protocol):
    name: str
    model: str

    def available(self) -> bool: ...

    async def complete(
        self,
        messages: Sequence[dict[str, str]],
        *,
        schema: dict[str, Any] | None = None,
    ) -> ProviderResult: ...


class BaseChatProvider(ABC):
    def __init__(self, *, name: str, model: str) -> None:
        self.name = name
        self.model = model

    @abstractmethod
    def available(self) -> bool:
        raise NotImplementedError

    @abstractmethod
    async def complete(
        self,
        messages: Sequence[dict[str, str]],
        *,
        schema: dict[str, Any] | None = None,
    ) -> ProviderResult:
        raise NotImplementedError

    @staticmethod
    def json_messages(
        messages: Sequence[dict[str, str]],
        schema: dict[str, Any] | None,
    ) -> list[dict[str, str]]:
        if schema is None:
            return list(messages)

        instruction = {
            "role": "system",
            "content": (
                "Return one JSON object instance only. Do not wrap it in markdown. "
                "Do not repeat, explain, or restate the schema itself. "
                f"Target schema: {json.dumps(schema, sort_keys=True)}"
            ),
        }
        return [instruction, *messages]
