from __future__ import annotations

import pytest

from app.ingest.polymarket.normalize import infer_market_family
from app.ingest.rss.sources import sources_for_market_families


@pytest.mark.parametrize(
    ("question", "slug", "expected"),
    [
        (
            "Will CPI come in below expectations this month?",
            "cpi-below-expectations",
            "us_macro",
        ),
        (
            "Will Bitcoin reach $100k by year end?",
            "bitcoin-100k",
            "crypto",
        ),
        (
            "Will OpenAI release GPT-5 before December?",
            "openai-gpt-5",
            "ai_megacap",
        ),
    ],
)
def test_infer_market_family_uses_domain_specific_signals(
    question: str,
    slug: str,
    expected: str,
) -> None:
    assert infer_market_family(question, slug) == expected


def test_sources_for_market_families_selects_family_specific_sources() -> None:
    crypto_keys = {source.key for source in sources_for_market_families({"crypto"})}
    ai_keys = {source.key for source in sources_for_market_families({"ai_megacap"})}
    macro_keys = {source.key for source in sources_for_market_families({"us_macro"})}

    assert {"coindesk", "coinbase_status"} <= crypto_keys
    assert {"openai_news", "nvidia_newsroom", "nvidia_developer_blog"} <= ai_keys
    assert {"fed_press_releases", "bls_cpi", "bls_employment"} <= macro_keys
