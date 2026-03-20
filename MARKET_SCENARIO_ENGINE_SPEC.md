# Market Scenario Engine — Specification

Version: 2.0 — Direction C: Collective Intelligence Debugger
Owner: Tan Le
Type: Curiosity-driven market intelligence engine
Setup: `uv sync` → add API keys → run

---

## 1. One-Paragraph Summary

Markets compress the world into a price. This engine decompresses it: expands a Polymarket probability back into actors, evidence, claims, catalysts, orderbook behavior, and scenarios — then compresses it again into a competing probability, and keeps score over time. The unique angle: it reads **who is moving the price** (flow analysis) alongside **what is happening in the world** (evidence analysis), and combines both through adversarial structured reasoning.

---

## 2. What Makes This Different

| Existing tool type | What it does | What it misses |
|---|---|---|
| Polymarket trading bots | Execute trades | No understanding of why |
| Analyst agents (Polybro, Jatevo) | LLM reads news → outputs probability | No adversarial debate, no flow analysis, no calibration |
| TradingAgents | Simulates a trading firm | No prediction markets, no calibration, output is buy/sell |
| Mantic | Calibrated AI superforecaster | Closed-source, no public reasoning traces |
| MiroFish | Social simulation → prediction | No ground truth measurement, herd bias |

**This engine combines**:
- Structured world state (entities, claims, catalysts) — from World Monitor thinking
- Orderbook flow decomposition (informed vs noise, volume regime) — from market microstructure
- Adversarial scenario reasoning (7 roles) — from superforecasting methodology
- Counterfactual injection — from MiroFish thinking
- Continuous calibration against Polymarket — from forecasting science

No open-source project currently does all five.

---

## 3. Goals (v1)

- Ingest Polymarket market metadata, prices, and orderbook snapshots
- Ingest evidence from curated news/RSS/macro/crypto sources
- Analyze orderbook flow: spread, imbalance, volume regime, trade size distribution
- Build structured world state per market (entities + claims + catalysts + flow signals)
- Generate scenario reports via 7 adversarial roles
- Support counterfactual "what-if" runs
- Log p_engine vs p_market daily with full reasoning trace
- Track calibration (Brier score, calibration curve) over resolved markets

## 4. Non-Goals (v1)

- Trading, wallets, execution
- Social simulation / agent swarms
- Every market on Polymarket (start with 10–20 across 3 families)
- Docker/PostgreSQL/GPU as requirement
- LangChain or any agent framework dependency

---

## 5. Target Markets

**A. US Macro** — FOMC, CPI, payrolls, rate-cut narratives
- Evidence decays in ~72h. Catalysts have clear schedules.

**B. Crypto Majors** — BTC/ETH milestones, ETF catalysts
- Evidence decays in ~12h. 24/7 flow. High narrative velocity.

**C. AI / Mega-Cap** — OpenAI/Google/Nvidia/Apple event markets
- Evidence decays in ~48h. Bridge between tech and market intelligence.

---

## 6. Domain Model

**Market** — question + metadata + family + resolution criteria

**MarketSnapshot** — price state at a moment (yes/no price, spread, volume, best bid/ask)

**FlowSignal** — orderbook behavior analysis at a moment:
- bid_ask_imbalance (-1 to +1)
- large_trade_ratio (% from big trades)
- volume_regime (quiet/normal/elevated/spike)
- spread_regime (tight/normal/wide)
- information_arrival (boolean: spread compression + volume spike)
- flow_narrative (1-sentence LLM summary)

**EvidenceItem** — news/data with provenance, authority score, embedding_id

**Entity** — actor (Fed, SEC, Nvidia, BTC...)

**Event** — real-world event with timeline

**Claim** — machine-tractable proposition from evidence

**Catalyst** — upcoming event likely to move probability

**ScenarioRun** — full reasoning pass:
- run_type: normal | counterfactual
- engine_probability, confidence_band
- scenario_json (3–5 scenarios with triggers/invalidators)
- critique_json ("what changes my mind")
- flow_context (FlowSignal summary)
- trace_json (full intermediate outputs)
- counterfactual_override (if applicable)

**DailyLog** — p_engine, p_market, delta, flow_signal, evidence snapshot, scenario summary

---

## 7. Flow Analyzer — The Direction C Core

### What it reads (Polymarket CLOB API, read-only)

- Best bid / best ask → spread over time
- Bid volume vs ask volume → directional imbalance
- Recent trade sizes → large (potentially informed) vs small (noise)
- Volume in time windows → regime detection
- Spread behavior around known events → information arrival

### What it asks

Instead of simulating a crowd (MiroFish), it **reads the real crowd**:

- "Is this price move driven by a few large trades or many small ones?"
- "Is the spread tightening (information arriving) or widening (uncertainty increasing)?"
- "When informed flow last disagreed with the crowd, what happened?"

### Output

FlowSignal per snapshot. Fed into World State Builder alongside evidence.

---

## 8. Scenario Engine — 7 Roles

| Role | Tier | Input | Output |
|---|---|---|---|
| Spec Agent | extract | Market question | Normalized proposition + ambiguities |
| Evidence Agent | reason | Evidence items + flow signals | Ranked evidence + flow interpretation |
| Base-Rate Agent | reason | Market question + historical context | Prior probability + analogies |
| Bull Agent | reason | World state | Strongest YES case with evidence IDs |
| Bear Agent | reason | World state | Strongest NO case with evidence IDs |
| Critic Agent | synthesize | Bull + Bear + Base-Rate outputs | Broken assumptions + gaps + "what changes my mind" |
| Synthesizer | synthesize | All above | Scenario tree + p_engine + confidence |

### Output contract

```json
{
  "market_id": "...",
  "run_type": "normal",
  "engine_probability": 0.58,
  "market_probability": 0.63,
  "delta": -0.05,
  "confidence_band": "medium",
  "flow_context": "Large YES-side trades (70% of volume) with tightening spread suggest informed buying.",
  "scenarios": [
    {"name": "Base", "p": 0.50, "description": "...", "triggers": [...], "invalidators": [...]},
    {"name": "Bull", "p": 0.30, "description": "...", "triggers": [...]},
    {"name": "Bear", "p": 0.20, "description": "...", "triggers": [...]}
  ],
  "key_unknowns": [...],
  "change_my_mind": [...],
  "evidence_ids_used": [...],
  "models_used": {"extract": "groq/llama-4-scout", "synthesize": "claude-sonnet-4-6"}
}
```

### Counterfactual

```python
run_counterfactual(world_state, {"catalyst": "Fed cuts 50bp instead of 25bp"})
# → mutated world state → re-run pipeline → compare scenario distributions
```

---

## 9. Calibration

### Daily log

For each tracked market, each day: p_market, p_engine, delta, flow_signal, top evidence, scenario summary.

### Metrics (after markets resolve)

- **Brier score** per family and overall
- **Calibration curve** — do 70% predictions resolve YES 70% of the time?
- **Delta accuracy** — when engine disagreed with market, who was right?
- **Flow signal value** — did "information arrival" detection predict subsequent price moves?
- **Retrospective** — for each wrong prediction, what evidence was missing?

### Why this matters

This is the feedback loop. Every other Polymarket AI tool is fire-and-forget. This one **learns from its mistakes** because it measures them.

---

## 10. Technology

See `AGENTS.md` §6 for full stack table.

### Cost per scenario run

| Component | Cost |
|---|---|
| Roles 1–5 (Groq free) | $0.00 |
| Critic (Claude Sonnet) | ~$0.03 |
| Synthesizer (Claude Sonnet) | ~$0.05 |
| Embeddings (OpenAI) | ~$0.0001 |
| **Total per market** | **~$0.08** |

20 markets/day = ~$1.60/day.

---

## 11. .env.example

```bash
# LLM Providers
GROQ_API_KEY=gsk_...
ANTHROPIC_API_KEY=sk-ant-...
OPENAI_API_KEY=sk-...

# Optional: Ollama local fallback
# OLLAMA_BASE_URL=http://localhost:11434

# Data Sources (public, no key needed)
POLYMARKET_BASE_URL=https://gamma-api.polymarket.com
COINGECKO_BASE_URL=https://api.coingecko.com/api/v3

# Operational
LOG_LEVEL=INFO
FETCH_INTERVAL_MINUTES=30
```

---

## 12. Build Order

**Week 1**: Intake + Flow (eyes open)
**Week 2**: World State + Scenarios (brain on)
**Week 3**: Calibration + Dashboard (feedback loop closed)

Detailed order in `AGENTS.md` §14.

---

## 13. v1 Acceptance Criteria

1. Tracks ≥1 market per family (macro, crypto, AI)
2. Stores snapshots + orderbook data with timestamps
3. Computes FlowSignal per snapshot
4. Stores evidence with provenance + embeddings
5. Produces structured WorldState per market
6. Produces structured ScenarioRun with full trace
7. Supports ≥1 counterfactual run
8. Logs p_engine vs p_market daily
9. Computes Brier score for ≥1 resolved market
10. Runs on any laptop: `uv sync` → keys → go

---

## 14. Failure Modes

**Product**: building dashboard before flow analyzer works. Building too many markets before one works well. Turning into a chatbot.

**Technical**: untyped JSON everywhere. Silent fetcher failures. Prompts without output schemas. No traces.

**Reasoning**: confusing flow signals with causation. Pretending scenario output = alpha. No calibration. No retrospectives.

**Process**: accepting AI output without understanding. Skipping spec. Code-first. Rabbit-holing on architecture before fetching real data.

---

## 15. References

1. [Polymarket Docs](https://docs.polymarket.com/)
2. [World Monitor](https://github.com/koala73/worldmonitor)
3. [MiroFish](https://github.com/666ghj/MiroFish)
4. [TradingAgents](https://github.com/TauricResearch/TradingAgents)
5. [Mantic](https://www.mantic.com/)
6. [OASIS paper](https://arxiv.org/abs/2411.11581)
7. [ForecastBench](https://arxiv.org/abs/2409.19839)
8. [Superforecasting (Tetlock)](https://goodjudgment.com/)
