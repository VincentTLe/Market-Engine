# Copilot repository instructions

Read and follow `AGENTS.md` as the main contract.

- Prefer small diffs. Respect folder boundaries (`AGENTS.md` §5).
- Do not invent API fields or DB columns.
- When changing schemas, update `app/db/models.py`.
- When changing behavior, update nearby docs.
- No trading/wallet/execution code.
- No LangChain/LangGraph/CrewAI — raw API + Pydantic.
- All LLM calls through `app/core/llm.py`.
- SQLite is the default. Do not assume PostgreSQL.
- External API calls are normal. Do not add offline-only constraints.
- Flow analysis code goes in `app/flow/`, not mixed into other layers.
- Prompt templates go in `prompts/`, not hardcoded in Python.
- Run checks before marking work complete.
