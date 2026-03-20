from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Self

import httpx

from app.core.config import Settings, get_settings
from app.ingest.polymarket.schemas import (
    DATA_TRADES_ADAPTER,
    GAMMA_MARKETS_ADAPTER,
    ClobOrderBookPayload,
    DataTradePayload,
    GammaMarketPayload,
)

DEFAULT_TIMEOUT_SECONDS = 20.0
DEFAULT_USER_AGENT = "market-scenario-engine/0.1"


class _BasePolymarketClient:
    def __init__(
        self,
        base_url: str,
        *,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._owns_client = http_client is None
        self._client = http_client or httpx.AsyncClient(
            base_url=base_url,
            headers={
                "Accept": "application/json",
                "User-Agent": DEFAULT_USER_AGENT,
            },
            timeout=DEFAULT_TIMEOUT_SECONDS,
        )

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_args: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def _get_json(
        self,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
    ) -> Any:
        response = await self._client.get(path, params=params)
        response.raise_for_status()
        return response.json()


class PolymarketGammaClient(_BasePolymarketClient):
    def __init__(
        self,
        *,
        settings: Settings | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        config = settings or get_settings()
        super().__init__(config.polymarket_gamma_url, http_client=http_client)

    async def list_markets(
        self,
        *,
        limit: int,
        active: bool = True,
        closed: bool = False,
        offset: int = 0,
    ) -> list[GammaMarketPayload]:
        payload = await self._get_json(
            "/markets",
            params={
                "limit": limit,
                "offset": offset,
                "active": str(active).lower(),
                "closed": str(closed).lower(),
            },
        )
        return GAMMA_MARKETS_ADAPTER.validate_python(payload)


class PolymarketClobClient(_BasePolymarketClient):
    def __init__(
        self,
        *,
        settings: Settings | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        config = settings or get_settings()
        super().__init__(config.polymarket_clob_url, http_client=http_client)

    async def get_order_book(self, token_id: str) -> ClobOrderBookPayload:
        payload = await self._get_json("/book", params={"token_id": token_id})
        return ClobOrderBookPayload.model_validate(payload)


class PolymarketDataClient(_BasePolymarketClient):
    def __init__(
        self,
        *,
        settings: Settings | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        config = settings or get_settings()
        super().__init__(config.polymarket_data_url, http_client=http_client)

    async def list_trades(
        self,
        *,
        condition_ids: Sequence[str] | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[DataTradePayload]:
        params: dict[str, Any] = {"limit": limit, "offset": offset}
        if condition_ids:
            params["market"] = ",".join(condition_ids)
        payload = await self._get_json("/trades", params=params)
        return DATA_TRADES_ADAPTER.validate_python(payload)
