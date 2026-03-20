from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.core.config import get_settings
from app.db import session as db_session
from app.db.models import Market, MarketSnapshot
from app.ingest.polymarket.client import (
    PolymarketClobClient,
    PolymarketDataClient,
    PolymarketGammaClient,
)
from app.ingest.polymarket.normalize import (
    normalize_market,
    normalize_order_book,
    normalize_trade,
)
from app.ingest.polymarket.store import (
    build_market_snapshot,
    extract_yes_token_id,
    load_tracked_markets,
    upsert_markets,
)


def _mock_client(
    handler: Callable[[httpx.Request], httpx.Response],
    *,
    base_url: str,
) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url=base_url)


@pytest.mark.asyncio
async def test_gamma_client_filters_binary_yes_no_markets() -> None:
    payload = [
        {
            "id": "m1",
            "question": "Will Bitcoin reach $100k?",
            "conditionId": "0x" + ("1" * 64),
            "slug": "bitcoin-100k",
            "description": "Binary market",
            "outcomes": "[\"Yes\", \"No\"]",
            "outcomePrices": "[\"0.42\", \"0.58\"]",
            "clobTokenIds": "[\"100\", \"200\"]",
            "active": True,
            "closed": False,
            "enableOrderBook": True,
            "acceptingOrders": True,
            "bestBid": 0.41,
            "bestAsk": 0.43,
            "lastTradePrice": 0.42,
            "volume24hr": 25000,
            "liquidity": 4000,
            "endDate": "2026-12-31T12:00:00Z",
            "questionID": "0x" + ("2" * 64),
            "events": [{"id": "evt-1"}],
        },
        {
            "id": "m2",
            "question": "Which school will X attend?",
            "conditionId": "0x" + ("3" * 64),
            "slug": "school-choice",
            "description": "Multi outcome market",
            "outcomes": "[\"Harvard\", \"NYU\", \"Other\"]",
            "outcomePrices": "[\"0.2\", \"0.3\", \"0.5\"]",
            "clobTokenIds": "[\"300\", \"400\", \"500\"]",
            "active": True,
            "closed": False,
            "enableOrderBook": True,
            "acceptingOrders": True,
        },
    ]

    async with _mock_client(
        lambda request: httpx.Response(200, json=payload),
        base_url="https://gamma-api.polymarket.com",
    ) as http_client:
        client = PolymarketGammaClient(http_client=http_client)
        payloads = await client.list_markets(limit=10)

    markets = [normalize_market(payload) for payload in payloads]
    assert len(markets) == 2
    assert markets[0].id == "m1"
    assert markets[0].yes_token_id == "100"
    assert markets[0].market_family == "crypto"
    assert markets[0].yes_price == pytest.approx(0.42)
    assert markets[1].is_binary_yes_no is False


@pytest.mark.asyncio
async def test_clob_client_sorts_unsorted_book_levels() -> None:
    payload = {
        "market": "0x" + ("1" * 64),
        "asset_id": "100",
        "timestamp": "1773965527193",
        "hash": "book-hash",
        "bids": [
            {"price": "0.41", "size": "10"},
            {"price": "0.45", "size": "12"},
            {"price": "0.43", "size": "11"},
        ],
        "asks": [
            {"price": "0.58", "size": "20"},
            {"price": "0.52", "size": "22"},
            {"price": "0.55", "size": "21"},
        ],
        "min_order_size": "5",
        "tick_size": "0.01",
        "neg_risk": False,
    }

    async with _mock_client(
        lambda request: httpx.Response(200, json=payload),
        base_url="https://clob.polymarket.com",
    ) as http_client:
        client = PolymarketClobClient(http_client=http_client)
        raw_book = await client.get_order_book("100")

    book = normalize_order_book(raw_book)
    assert [level.price for level in book.bids[:3]] == [0.45, 0.43, 0.41]
    assert [level.price for level in book.asks[:3]] == [0.52, 0.55, 0.58]
    assert book.best_bid == pytest.approx(0.45)
    assert book.best_ask == pytest.approx(0.52)


@pytest.mark.asyncio
async def test_data_client_normalizes_trade_side_and_market_filter() -> None:
    payload = [
        {
            "proxyWallet": "0x" + ("a" * 40),
            "side": "BUY",
            "asset": "100",
            "conditionId": "0x" + ("1" * 64),
            "size": 15.5,
            "price": 0.26,
            "timestamp": 1773965269,
            "title": "Will Bitcoin reach $100k?",
            "slug": "bitcoin-100k",
            "outcome": "Yes",
            "transactionHash": "0x" + ("b" * 64),
        }
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["market"] == "0x" + ("1" * 64)
        return httpx.Response(200, json=payload)

    async with _mock_client(
        handler,
        base_url="https://data-api.polymarket.com",
    ) as http_client:
        client = PolymarketDataClient(http_client=http_client)
        raw_trades = await client.list_trades(condition_ids=["0x" + ("1" * 64)], limit=5)

    trades = [normalize_trade(payload) for payload in raw_trades]
    assert len(trades) == 1
    assert trades[0].side == "buy"
    assert trades[0].condition_id == "0x" + ("1" * 64)
    assert trades[0].notional_usd == pytest.approx(4.03)


def test_gamma_market_payload_fails_fast_on_invalid_json_encoded_list() -> None:
    from app.ingest.polymarket.schemas import GammaMarketPayload

    with pytest.raises(ValidationError):
        GammaMarketPayload.model_validate(
            {
                "id": "m1",
                "question": "Broken market",
                "conditionId": "0x" + ("1" * 64),
                "outcomes": "not-json",
                "outcomePrices": "[\"0.4\", \"0.6\"]",
                "clobTokenIds": "[\"100\", \"200\"]",
            }
        )


@pytest.mark.asyncio
async def test_polymarket_store_persists_market_and_snapshot(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_path = tmp_path / "polymarket.db"
    market_payload = {
        "id": "m1",
        "question": "Will Bitcoin reach $100k?",
        "conditionId": "0x" + ("1" * 64),
        "slug": "bitcoin-100k",
        "description": "Binary market",
        "outcomes": "[\"Yes\", \"No\"]",
        "outcomePrices": "[\"0.42\", \"0.58\"]",
        "clobTokenIds": "[\"100\", \"200\"]",
        "active": True,
        "closed": False,
        "enableOrderBook": True,
        "acceptingOrders": True,
        "bestBid": 0.41,
        "bestAsk": 0.43,
        "lastTradePrice": 0.42,
        "volume24hr": 25000,
        "liquidity": 4000,
        "endDate": "2026-12-31T12:00:00Z",
    }
    order_book_payload = {
        "market": "0x" + ("1" * 64),
        "asset_id": "100",
        "timestamp": "1773965527193",
        "hash": "book-hash",
        "bids": [
            {"price": "0.41", "size": "10"},
            {"price": "0.45", "size": "12"},
        ],
        "asks": [
            {"price": "0.58", "size": "20"},
            {"price": "0.52", "size": "22"},
        ],
        "min_order_size": "5",
        "tick_size": "0.01",
        "neg_risk": False,
    }

    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_path.as_posix()}")
    get_settings.cache_clear()
    await db_session.dispose_engine()
    await db_session.init_db()

    try:
        from app.ingest.polymarket.schemas import (
            ClobOrderBookPayload,
            GammaMarketPayload,
        )

        market = normalize_market(GammaMarketPayload.model_validate(market_payload))
        order_book = normalize_order_book(ClobOrderBookPayload.model_validate(order_book_payload))

        async with db_session.session_scope() as session:
            await upsert_markets(session, [market])

        async with db_session.session_scope() as session:
            tracked_markets = await load_tracked_markets(session, limit=10)

        assert len(tracked_markets) == 1
        assert extract_yes_token_id(tracked_markets[0]) == "100"

        async with db_session.session_scope() as session:
            session.add(build_market_snapshot(tracked_markets[0], order_book))

        async with db_session.session_scope() as session:
            stored_market = await session.scalar(select(Market).where(Market.id == "m1"))
            stored_snapshot = await session.scalar(select(MarketSnapshot))

        assert stored_market is not None
        assert stored_market.family.value == "crypto"
        assert stored_snapshot is not None
        assert stored_snapshot.best_bid == pytest.approx(0.45)
        assert stored_snapshot.best_ask == pytest.approx(0.52)
        assert stored_snapshot.yes_price == pytest.approx(0.485)
    finally:
        await db_session.dispose_engine()
        get_settings.cache_clear()


def test_build_market_snapshot_uses_last_trade_when_spread_is_too_wide() -> None:
    from datetime import UTC, datetime

    from app.ingest.polymarket.types import (
        ClobOrderBook,
        OrderBookLevel,
        StoredMarketMetadata,
        TrackedMarket,
    )

    tracked_market = TrackedMarket(
        id="m1",
        slug="wide-spread",
        question="Wide spread market",
        market_family="crypto",
        metadata=StoredMarketMetadata(
            condition_id="0x" + ("1" * 64),
            yes_token_id="100",
            last_trade_price=0.37,
            outcome_prices=[0.41, 0.59],
        ),
    )
    order_book = ClobOrderBook(
        market="0x" + ("1" * 64),
        asset_id="100",
        observed_at=datetime.now(UTC),
        bids=[OrderBookLevel(price=0.20, size=10)],
        asks=[OrderBookLevel(price=0.45, size=12)],
    )

    snapshot = build_market_snapshot(tracked_market, order_book)

    assert snapshot.yes_price == pytest.approx(0.37)
