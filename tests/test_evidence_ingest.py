from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

from app.core.config import Settings, get_settings
from app.db import session as db_session
from app.db.models import EvidenceRecord
from app.ingest.evidence_store import load_relevant_evidence
from app.ingest.macro import FredClient, FredSeriesDefinition
from app.ingest.polymarket.normalize import normalize_market
from app.ingest.polymarket.schemas import GammaMarketPayload
from app.ingest.polymarket.store import load_tracked_markets, upsert_markets
from app.ingest.rss import RssFeedClient, RssFeedEntry, RssSourceDefinition, parse_feed
from app.ingest.rss.sources import RSS_SOURCE_REGISTRY
from app.jobs.fetch_evidence import fetch_and_store_evidence
from app.world_state.types import EvidenceItem


def _mock_client(
    handler: Callable[[httpx.Request], httpx.Response],
    *,
    base_url: str,
) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url=base_url)


class StubRssClient:
    def __init__(self, entries_by_source: dict[str, list[RssFeedEntry]]) -> None:
        self.entries_by_source = entries_by_source

    async def fetch_entries(
        self,
        source: RssSourceDefinition,
        *,
        limit: int,
    ) -> list[RssFeedEntry]:
        return self.entries_by_source.get(source.key, [])[:limit]


class StubSemanticIndex:
    def __init__(self) -> None:
        self.items: list[EvidenceItem] = []

    def upsert(self, items: Sequence[EvidenceItem]) -> None:
        self.items.extend(items)


def test_parse_feed_parses_rss_items() -> None:
    xml_text = """\
    <rss version="2.0">
      <channel>
        <item>
          <title>Consumer Price Index Summary</title>
          <link>https://www.bls.gov/news.release/cpi.nr0.htm</link>
          <guid>cpi-1</guid>
          <description>Inflation cooled modestly in February.</description>
          <pubDate>Thu, 19 Mar 2026 08:30:00 GMT</pubDate>
        </item>
      </channel>
    </rss>
    """

    entries = parse_feed(xml_text)

    assert len(entries) == 1
    assert entries[0].entry_id == "cpi-1"
    assert entries[0].title == "Consumer Price Index Summary"
    assert entries[0].url == "https://www.bls.gov/news.release/cpi.nr0.htm"
    assert entries[0].summary == "Inflation cooled modestly in February."
    assert entries[0].published_at is not None


@pytest.mark.asyncio
async def test_rss_feed_client_follows_redirects() -> None:
    xml_text = """\
    <rss version="2.0">
      <channel>
        <item>
          <title>Redirected feed item</title>
          <link>https://example.com/item</link>
          <guid>redirect-1</guid>
        </item>
      </channel>
    </rss>
    """
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        if request.url.path == "/redirect":
            return httpx.Response(
                308,
                headers={"Location": "https://feeds.example.com/final.xml"},
            )
        if request.url.path == "/final.xml":
            return httpx.Response(200, text=xml_text)
        raise AssertionError(f"Unexpected request: {request.url}")

    async with _mock_client(handler, base_url="https://feeds.example.com") as http_client:
        client = RssFeedClient(http_client=http_client)
        entries = await client.fetch_entries(
            RssSourceDefinition(
                key="redirected",
                feed_url="https://feeds.example.com/redirect",
                authority_score=0.8,
                market_families=["us_macro"],
                default_keywords=["test"],
                publisher="Redirected Feed",
            ),
            limit=5,
        )

    assert len(entries) == 1
    assert entries[0].entry_id == "redirect-1"
    assert calls == [
        "https://feeds.example.com/redirect",
        "https://feeds.example.com/final.xml",
    ]


@pytest.mark.asyncio
async def test_fred_client_builds_candidates_from_latest_observation() -> None:
    settings = Settings(fred_api_key="test-key", fred_base_url="https://api.stlouisfed.org")
    payload = {
        "observations": [
            {"date": "2026-02-01", "value": "."},
            {"date": "2026-01-01", "value": "3.1"},
        ]
    }

    async with _mock_client(
        lambda request: httpx.Response(200, json=payload),
        base_url=settings.fred_base_url,
    ) as http_client:
        client = FredClient(settings=settings, http_client=http_client)
        candidates = await client.fetch_candidates(
            series_definitions=[
                FredSeriesDefinition(
                    series_id="UNRATE",
                    title="Civilian Unemployment Rate",
                    keywords=["unemployment", "jobs"],
                    units_hint="percent",
                )
            ]
        )

    assert len(candidates) == 1
    assert candidates[0].source == "fred"
    assert candidates[0].url.endswith("/UNRATE")
    assert "3.1" in (candidates[0].summary or "")


@pytest.mark.asyncio
async def test_fetch_evidence_persists_and_retrieves_relevant_market_evidence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_path = tmp_path / "evidence.db"
    chroma_path = tmp_path / "chroma"
    market_payload = {
        "id": "m1",
        "question": "Will CPI come in below expectations this month?",
        "conditionId": "0x" + ("1" * 64),
        "slug": "cpi-below-expectations",
        "description": "Macro binary market",
        "outcomes": '["Yes", "No"]',
        "outcomePrices": '["0.46", "0.54"]',
        "clobTokenIds": '["100", "200"]',
        "active": True,
        "closed": False,
        "enableOrderBook": True,
        "acceptingOrders": True,
    }

    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CHROMA_PERSIST_DIRECTORY", chroma_path.as_posix())
    get_settings.cache_clear()
    await db_session.dispose_engine()
    await db_session.init_db()

    try:
        market = normalize_market(GammaMarketPayload.model_validate(market_payload))
        async with db_session.session_scope() as session:
            await upsert_markets(session, [market])

        rss_client = StubRssClient(
            {
                "bls_cpi": [
                    RssFeedEntry(
                        entry_id="cpi-1",
                        title="Consumer Price Index Summary",
                        url="https://www.bls.gov/news.release/cpi.nr0.htm",
                        summary="Inflation softened slightly in the latest release.",
                    )
                ],
                "bls_employment": [
                    RssFeedEntry(
                        entry_id="jobs-1",
                        title="Employment Situation Summary",
                        url="https://www.bls.gov/news.release/empsit.nr0.htm",
                        summary="Payroll growth came in above consensus.",
                    )
                ],
            }
        )
        semantic_index = StubSemanticIndex()

        tracked_count, rss_count, fred_count, stored_count = await fetch_and_store_evidence(
            rss_client=rss_client,
            fred_client=None,
            semantic_index=semantic_index,
            limit_per_source=5,
        )

        assert tracked_count == 1
        assert rss_count == 2
        assert fred_count == 0
        assert stored_count == 2
        assert len(semantic_index.items) == 2

        async with db_session.session_scope() as session:
            tracked_markets = await load_tracked_markets(session, limit=5)
            stored_records = (await session.execute(select(EvidenceRecord))).scalars().all()
            relevant = await load_relevant_evidence(session, market=tracked_markets[0], limit=5)

        assert len(stored_records) == 2
        assert len(relevant) == 2
        assert relevant[0].title == "Consumer Price Index Summary"
        assert relevant[0].source == RSS_SOURCE_REGISTRY["bls_cpi"].key
    finally:
        await db_session.dispose_engine()
        get_settings.cache_clear()
