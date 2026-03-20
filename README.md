# Market Scenario Engine

**A curiosity-driven engine that reverse-engineers prediction markets.**

Markets compress the world into a single number. This engine decompresses it: who is trading, what evidence exists, what narratives are driving prices, where the crowd might be wrong — and keeps score over time.

## What it does

1. **Watches** Polymarket markets (macro, crypto, AI/mega-cap events)
2. **Reads the orderbook** — analyzes flow patterns (informed vs noise, volume regimes, spread dynamics)
3. **Reads the world** — ingests evidence from news, RSS, macro data, crypto prices
4. **Structures it** — builds a typed world state: entities, claims, catalysts, flow signals
5. **Debates it** — 7 adversarial AI roles argue about what's likely to happen
6. **Compares it** — engine probability vs market probability, daily
7. **Learns** — tracks calibration (Brier score) over resolved markets

## What it is NOT

- Not a trading bot (no execution, no wallets)
- Not a social simulation (not MiroFish)
- Not a dashboard-only tool (it reasons, not just displays)

## Quick Start

```bash
git clone https://github.com/[you]/market-scenario-engine
cd market-scenario-engine

uv venv
source .venv/bin/activate
uv sync

cp .env.example .env
# Add: GEMINI_API_KEY, GROQ_API_KEY

uv run python scripts/init_db.py
uv run python -m app.jobs.fetch_markets
uv run python -m app.jobs.fetch_snapshots
uv run python -m app.jobs.fetch_evidence
uv run python -m app.jobs.run_scenarios
uv run streamlit run app/dashboard/app.py
```

## Interactive App

The Streamlit app is now a visual market lab, not just a thin admin page.

It gives you:

- a market picker with family/search filters
- a mission-control overview for the selected market
- a demo walkthrough that explains the pipeline step by step
- a scenario diff lab for comparing two stored runs
- a counterfactual studio for interactive what-if reruns
- evidence and debate trace inspection
- replay charts and recent pipeline manifests

Launch it locally:

```bash
uv run streamlit run app/dashboard/app.py
```

Default Streamlit config now binds to `0.0.0.0:8501`, so the app is easier to
open from IDE port forwarding as well as a local browser.

## Stack

Python 3.12+ · FastAPI · Pydantic v2 · SQLite · ChromaDB · Groq (free) · Claude Sonnet 4.6 · Streamlit

No Docker required. No PostgreSQL required. No GPU required.

## Docs

- [AGENTS.md](AGENTS.md) — development contract
- [CLAUDE.md](CLAUDE.md) — AI collaboration rules
- [Specification](MARKET_SCENARIO_ENGINE_SPEC.md) — full product/technical spec

## Inspired by

[Polymarket](https://polymarket.com) · [World Monitor](https://github.com/koala73/worldmonitor) · [MiroFish](https://github.com/666ghj/MiroFish) · [TradingAgents](https://github.com/TauricResearch/TradingAgents) · [Mantic](https://www.mantic.com) · [Superforecasting](https://goodjudgment.com)

## License

MIT
