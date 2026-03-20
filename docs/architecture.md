# Architecture

## Current Choice

This repository currently uses a **modular monolith** architecture.

The code is split by pipeline layer, but everything still lives in one Python
application and one repository:

1. `app/ingest/`
2. `app/flow/`
3. `app/world_state/`
4. `app/scenario/`
5. `app/evals/`
6. `app/api/` and `app/dashboard/`

This matches the project goal in `AGENTS.md`: laptop-first, low-ops, typed, and
easy to reason about locally.

## End-to-End Flow

The intended runtime flow is:

1. Fetch market metadata and orderbook snapshots from Polymarket.
2. Normalize raw snapshots into typed domain objects.
3. Run flow analysis to produce a `FlowSignal`.
4. Fetch and rank evidence items.
5. Build a `WorldState` that joins market probability, evidence, entities,
   claims, catalysts, and flow.
6. Run the scenario engine to produce a `ScenarioOutput`.
7. Persist snapshots, flow signals, scenario runs, and daily logs.
8. Expose results through FastAPI and Streamlit.

## Package Responsibilities

### `app/core`

- `config.py`: environment-backed settings and family configuration
- `logging.py`: structured logging setup
- `llm.py`: thin router and public LLM exports
- `llm_types.py`: shared provider/router contracts
- `llm_providers.py`: concrete provider adapters

### `app/db`

- `models.py`: SQLAlchemy schema for all persistent artifacts
- `session.py`: async engine/session lifecycle and DB initialization

### `app/flow`

- `types.py`: orderbook, trade, and flow contracts
- `analyzer.py`: spread, imbalance, volume regime, and information-arrival logic
- `classifier.py`: informed/mixed/noise heuristic labels

### `app/world_state`

- `types.py`: typed evidence/world-state contracts
- `extractors.py`: heuristic entity and claim extraction
- `scoring.py`: evidence freshness/authority scoring
- `semantic.py`: Chroma-backed semantic evidence index
- `builder.py`: joins evidence and flow into a `WorldState`

### `app/scenario`

- `output_schema.py`: final scenario output contract
- `engine.py`: role-based LLM orchestration and output normalization
- `role_schemas.py`: typed role output contracts
- `prompting.py`: prompt loader and message builders
- `counterfactual.py`: override and diff helpers

### `app/evals`

- `calibration.py`: Brier score and calibration bins
- `drift.py`: engine-vs-market delta summaries
- `replay.py`: chronological replay helpers

### `app/jobs`

Entry points for scheduled or manual orchestration. Current jobs now separate
network fetch from persistence so DB sessions stay short and easier to reason
about.

### `app/ingest/polymarket`

- `client.py`: HTTP-only Gamma/CLOB/Data API clients
- `schemas.py`: fail-fast raw payload validation for external API responses
- `normalize.py`: pure transforms from raw payloads to typed domain objects
- `types.py`: normalized Polymarket market, book, and trade contracts
- `store.py`: DB mapping helpers and displayed-price resolution for snapshots

### `app/ingest/rss`

- `client.py`: typed RSS/Atom fetcher and parser
- `sources.py`: curated feed registry by market family
- `normalize.py`: feed-entry to evidence-candidate transforms

### `app/ingest/macro`

- `fred.py`: optional FRED macro-data intake for structured macro evidence

## Current API Smoke Path

FastAPI now exposes a typed orchestration endpoint at `POST /pipeline/run`.

That route is intentionally narrow:

1. accept a normalized market snapshot, history, trades, and evidence payload
2. run `analyze_flow(...)`
3. build a `WorldState`
4. run the scenario engine or counterfactual helper
5. return all intermediate artifacts in one response for inspection

It is a development bridge, not the final production ingestion path. The real
runtime should still move toward `jobs -> ingest -> DB -> scenario -> API`.

## Current Reality

The repository is **not yet a full pipeline**. What exists today is a typed
foundation plus live ingestion and LLM-backed scenario reasoning:

- database schema
- Polymarket market discovery and orderbook snapshot ingestion
- RSS evidence ingestion with official macro feeds
- optional FRED macro evidence ingestion
- flow analysis
- world-state assembly
- DB-backed scenario batch runs with daily logs
- LLM-driven scenario engine using versioned prompt templates
- evaluation helpers
- DB-backed FastAPI catalog, trace, replay, and daily-log endpoints
- a multipage Streamlit market lab with walkthrough, diff, counterfactual, replay,
  evidence, debate, and pipeline views

What is still missing:

- broader crypto and AI/mega-cap source coverage
- scheduled orchestration across all stages
- richer calibration/replay over resolved markets

## Where Heuristics Still Remain

The scenario engine is now fully LLM-driven. Small heuristics still remain in
other layers where deterministic rules are cheaper and easier to validate:

- `app/flow/classifier.py` labels informed vs mixed vs noise flow
- `app/world_state/extractors.py` does lightweight entity and claim extraction
- `app/world_state/scoring.py` blends freshness and authority into evidence scores

These are intentional in v1 because they are easy to test, cheap to run, and
replaceable later if measured quality says they are the bottleneck.

## Near-Term Direction

The next architecture step should still stay inside the modular monolith:

1. implement Polymarket clients in `app/ingest/polymarket/`
2. keep expanding source coverage and market-family routing quality
3. improve prompt quality, retrieval context, and model routing economics
4. keep evals and storage stable while the reasoning layer improves
