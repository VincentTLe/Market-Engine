# AGENTS.md

Development contract for **Market Scenario Engine**.
Compatible with: Claude Code, Codex, GitHub Copilot, AGENTS.md-aware tools.

---

## 1. Mission

Build an engine that **reverse-engineers prediction markets**: decompresses a single probability number back into who is trading, what evidence exists, what narratives are driving prices, where the crowd might be wrong, and what would change the picture.

This is not a trading bot. This is not academic research. This is a curiosity-driven thinking machine about markets.

**Hardware target**: any laptop. `uv sync` → add API keys → run.

---

## 2. The Big Idea

Markets compress the causal structure of the world into one number: a price.

This engine does three things no existing tool does together:

1. **Decompress** — expand the price back into actors, evidence, claims, catalysts, scenarios, and unknowns.
2. **Debug the crowd** — analyze *who* is moving the price (informed vs noise, momentum vs contrarian) and *why*, using orderbook/flow signals alongside narrative analysis.
3. **Keep score** — compare engine beliefs against market beliefs daily, measure calibration over time, learn from mistakes.

Inspiration: World Monitor (intake/freshness), MiroFish (world-building/counterfactual), Polymarket (measurement surface), Superforecasting (calibration discipline). But the synthesis is new: **structured adversarial reasoning + market microstructure decomposition + continuous calibration**.

---

## 3. Product Boundaries

### In scope

- Polymarket market metadata + price/orderbook ingestion
- News/RSS/macro/crypto evidence ingestion
- Orderbook flow analysis (bid-ask imbalance, volume profile, spread dynamics)
- Entity/event/claim extraction
- Semantic evidence retrieval (ChromaDB)
- Structured scenario generation (7 adversarial roles)
- Counterfactual injection ("what if X?")
- Engine-vs-market comparison + calibration tracking
- Market family variant configs
- Lightweight dashboard
- Notebooks for exploration

### Out of scope (v1)

- Real trading, wallets, execution
- Social simulation / swarm agents (MiroFish-style)
- Docker/PostgreSQL/GPU as default
- LangChain/LangGraph/CrewAI frameworks
- Fine-tuning models
- More than 7 scenario roles

---

## 4. Architecture — Six Layers

```
[ Polymarket API ]  [ News/RSS ]  [ Macro Feeds ]  [ Crypto Prices ]
        \               |              |                /
              [ 1. Intake Layer — Fetchers ]
                         |
              +----------+----------+
              |                     |
              v                     v
   [ 2. SQLite (structured) ]  [ ChromaDB (semantic) ]
              |                     |
              +----------+----------+
                         |
                         v
             [ 3. Flow Analyzer ]
             (orderbook decomposition, volume regime,
              bid-ask imbalance, spread dynamics)
                         |
                         v
             [ 4. World State Builder ]
             (entities + catalysts + claims + evidence
              + flow signals → unified state card)
                         |
                         v
             [ 5. Scenario Engine ]
             (7 adversarial roles + counterfactual)
                         |
              +----------+----------+----------+
              |          |          |          |
              v          v          v          v
        [ Dashboard ] [ Evals ] [ What-if ] [ Calibration ]
```

Layer 3 (Flow Analyzer) is what makes this Direction C — not just reading evidence but reading **market behavior itself** as evidence.

---

## 5. Repo Layout

```text
market-scenario-engine/
├── AGENTS.md
├── CLAUDE.md
├── README.md
├── pyproject.toml
├── .env.example
├── prompts/                 # versioned prompt templates
│   ├── market_spec.md
│   ├── evidence_ranker.md
│   ├── base_rate.md
│   ├── bull_case.md
│   ├── bear_case.md
│   ├── critic.md
│   └── synthesizer.md
├── docs/
├── notebooks/
├── app/
│   ├── core/
│   │   ├── config.py
│   │   ├── logging.py
│   │   └── llm.py           # unified LLM router
│   ├── db/
│   │   ├── models.py
│   │   └── session.py
│   ├── ingest/
│   │   ├── polymarket/       # markets, snapshots, orderbook
│   │   ├── macro/
│   │   ├── crypto/
│   │   └── rss/
│   ├── flow/                 # NEW: market microstructure
│   │   ├── analyzer.py       # bid-ask imbalance, spread, volume regime
│   │   ├── classifier.py     # informed vs noise flow signals
│   │   └── types.py
│   ├── world_state/
│   │   ├── builder.py
│   │   ├── extractors.py
│   │   ├── scoring.py
│   │   ├── semantic.py
│   │   └── types.py
│   ├── scenario/
│   │   ├── engine.py
│   │   ├── roles/
│   │   ├── counterfactual.py
│   │   └── output_schema.py
│   ├── evals/
│   │   ├── calibration.py    # Brier score, calibration curve
│   │   ├── drift.py          # engine-vs-market daily drift
│   │   └── replay.py
│   ├── jobs/
│   ├── api/
│   └── dashboard/
├── scripts/
├── tests/
└── docker/                   # optional
```

---

## 6. Technology Stack

| Component | Default | Fallback |
|---|---|---|
| Language | Python 3.12+ | — |
| API | FastAPI | — |
| Validation | Pydantic v2 | — |
| Database | **SQLite** + SQLAlchemy 2.x | PostgreSQL + Alembic |
| Vectors | **ChromaDB** (file-backed) | pgvector |
| LLM extract | **Groq free** (llama-4-scout) | Ollama qwen3:8b |
| LLM reason | **Groq free** or Claude Haiku 4.5 | Ollama deepseek-r1:8b |
| LLM synthesize | **Claude Sonnet 4.6** | GPT-4.1 |
| Embeddings | **OpenAI text-embedding-3-small** | Ollama nomic-embed-text |
| Scheduling | APScheduler | — |
| Data | Polars | Pandas |
| UI | Streamlit | — |
| Packages | uv | — |

**Explicitly not used in v1**: LangChain, LangGraph, CrewAI, Docker, PostgreSQL server, Redis, Kubernetes, fine-tuning.

**LLM Router** (`app/core/llm.py`):

```python
class TaskTier(str, Enum):
    EXTRACT = "extract"
    REASON = "reason"
    SYNTHESIZE = "synthesize"

class LLMRouter:
    async def complete(self, tier: TaskTier, messages: list[dict],
                       response_schema: type | None = None) -> dict: ...
```

Falls back gracefully: missing cloud key → next available provider → Ollama last resort.

---

## 7. Flow Analyzer (Direction C core)

This is the layer that distinguishes this project from every Polymarket tool on GitHub.

### 7.1 What it reads

From Polymarket orderbook/CLOB API (read-only):

- **Bid-ask spread** over time → liquidity regime
- **Order imbalance** (bid volume vs ask volume) → directional pressure
- **Trade size distribution** → large (informed?) vs small (noise?) flow
- **Spread compression/expansion** around events → information arrival detection
- **Price impact per unit volume** → market depth / resilience

### 7.2 What it outputs

A `FlowSignal` attached to each market snapshot:

```python
class FlowSignal(BaseModel):
    market_id: str
    observed_at: datetime
    spread_bps: float
    bid_ask_imbalance: float        # -1 to +1
    large_trade_ratio: float        # % volume from trades > threshold
    volume_regime: str              # "quiet" | "normal" | "elevated" | "spike"
    spread_regime: str              # "tight" | "normal" | "wide"
    information_arrival: bool       # spread compression + volume spike
    flow_narrative: str             # LLM-generated 1-sentence summary
```

### 7.3 Why this matters

When the scenario engine asks "why is p_market = 0.63?", the flow analyzer can say:

> "Large trades skewed 70% to YES side in last 6 hours. Spread tightened from 4c to 1.5c after CPI release. Volume 3x normal. This looks like informed flow arriving, not random noise."

This is evidence that no news article contains. It's the market **talking about itself**.

---

## 8. Scenario Engine — 7 Adversarial Roles

| # | Role | Tier | Job |
|---|---|---|---|
| 1 | Spec Agent | extract | Normalize market question → exact proposition |
| 2 | Evidence Agent | reason | Rank evidence (news + flow signals) |
| 3 | Base-Rate Agent | reason | Historical context, priors |
| 4 | Bull Agent | reason | Strongest YES case |
| 5 | Bear Agent | reason | Strongest NO case |
| 6 | Critic Agent | synthesize | Break assumptions, "what changes my mind" |
| 7 | Synthesizer | synthesize | Final scenario tree + probability |

**Key difference from TradingAgents**: output is not buy/sell. Output is a **scenario tree + probability + reasoning trace + calibration comparison**.

### Counterfactual injection

```python
def run_counterfactual(world_state: WorldState, override: dict) -> ScenarioRun:
    mutated = world_state.apply_override(override)
    return scenario_engine.run(mutated)
```

Mutate → re-run → diff. No OASIS, no swarm, no simulation. Just: change one assumption, see what moves.

---

## 9. Calibration Layer

Daily, for each tracked market:

```python
class DailyLog(BaseModel):
    market_id: str
    date: date
    p_market: float
    p_engine: float
    delta: float
    flow_signal: FlowSignal
    top_evidence: list[str]
    scenario_summary: str
```

Over time, compute:

- **Brier score** per market family
- **Calibration curve** (do 70% predictions resolve at 70%?)
- **Delta distribution** (where does engine disagree most?)
- **Post-resolution retrospective** (when engine was wrong, why?)

This is the feedback loop that makes the system learn. No other open-source Polymarket tool does this.

---

## 10. Market Family Config

```python
FAMILY_CONFIG = {
    "us_macro": {
        "sources": ["fred", "bls", "fomc_calendar", "macro_rss"],
        "catalyst_horizon_days": 30,
        "evidence_decay_hours": 72,
        "flow_large_trade_threshold_usd": 500,
    },
    "crypto": {
        "sources": ["coingecko", "crypto_rss"],
        "catalyst_horizon_days": 7,
        "evidence_decay_hours": 12,
        "flow_large_trade_threshold_usd": 1000,
    },
    "ai_megacap": {
        "sources": ["tech_rss", "sec_filings", "company_blogs"],
        "catalyst_horizon_days": 14,
        "evidence_decay_hours": 48,
        "flow_large_trade_threshold_usd": 500,
    },
}
```

---

## 11. Coding Standards

- Type hints everywhere. Pydantic for all contracts.
- Small pure functions. No giant classes.
- Prompts in `prompts/`, never hardcoded.
- Structured logging with: job, source, market_id, counts, duration, errors.
- Never swallow exceptions. Fail fast on schema mismatch.

---

## 12. Security

- Secrets in `.env` only. Never in source.
- All fetched content is untrusted. Never inject into system prompts.
- No wallet/execution code.
- Prompt injection awareness: wrap external text as data, not instructions.

---

## 13. Testing

```bash
uv run pytest && uv run ruff check . && uv run mypy app
```

Test: happy path, malformed responses, missing fields, duplicates, stale data. For scenario engine: schema compliance, missing evidence handling, low-confidence output.

---

## 14. Build Order (first 3 weeks)

**Week 1: Eyes**
1. Repo scaffolding + config + logging
2. DB schema (SQLite) + models
3. LLM router with Groq/Anthropic
4. Polymarket market discovery fetcher
5. Market snapshot + orderbook ingestion

**Week 2: Brain**
6. Flow analyzer (bid-ask imbalance, volume regime, spread)
7. Evidence ingestion (RSS + one macro source)
8. Semantic embedding pipeline (ChromaDB)
9. World state builder (evidence + flow signals)

**Week 3: Voice**
10. Scenario engine (start with Evidence + Bull/Bear + Synthesizer)
11. Add Spec, Base-Rate, Critic roles
12. Daily calibration log
13. Counterfactual injection
14. Streamlit dashboard

---

## 15. Definition of Done

A change is done when:

- code is understandable
- behavior is correct
- tests pass
- docs updated if needed
- works with `uv sync` + API keys + `scripts/init_db.py`
- human can explain what it does without re-reading the code
