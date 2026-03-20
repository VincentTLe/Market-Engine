from __future__ import annotations

from typing import Any

from app.core.llm import TaskTier


class FakeScenarioRouter:
    def __init__(self) -> None:
        self.responses: dict[TaskTier, list[dict[str, Any]]] = {
            TaskTier.EXTRACT: [
                {
                    "normalized_proposition": "US CPI will print below consensus.",
                    "ambiguities": ["Consensus source is not specified."],
                    "resolution_notes": ["Use the standard economist median."],
                    "_meta": {"provider": "fake", "model": "extract-model"},
                }
            ],
            TaskTier.REASON: [
                {
                    "ranked_evidence_ids": ["ev-1", "ev-2"],
                    "top_supporting_points": ["Shelter disinflation is broadening."],
                    "top_contradicting_points": ["Services inflation remains sticky."],
                    "flow_interpretation": "Flow looks informed and leans YES.",
                    "_meta": {"provider": "fake", "model": "reason-model"},
                },
                {
                    "prior_probability": 0.56,
                    "analogs": ["Recent softer shelter prints."],
                    "why_this_case_is_different": ["Energy volatility is higher this month."],
                    "_meta": {"provider": "fake", "model": "reason-model"},
                },
                {
                    "thesis": "Cooling shelter and goods prices support a softer CPI print.",
                    "supporting_evidence_ids": ["ev-1"],
                    "triggers": ["Rent measures continue to ease."],
                    "invalidators": ["Energy spikes late in the month."],
                    "_meta": {"provider": "fake", "model": "reason-model"},
                },
                {
                    "thesis": "Sticky services and wages could keep CPI above expectations.",
                    "supporting_evidence_ids": ["ev-2"],
                    "triggers": ["Core services remain firm."],
                    "invalidators": ["Used car prices fall sharply."],
                    "_meta": {"provider": "fake", "model": "reason-model"},
                },
            ],
            TaskTier.SYNTHESIZE: [
                {
                    "assumption_failures": ["Housing data may lag real-time rents."],
                    "missing_evidence": ["Updated Cleveland Fed nowcast."],
                    "change_my_mind": ["A hot PPI revision would weaken the YES case."],
                    "_meta": {"provider": "fake", "model": "synth-model"},
                },
                {
                    "engine_probability": 0.61,
                    "confidence_band": "medium",
                    "scenarios": [
                        {
                            "name": "Base",
                            "p": 0.5,
                            "description": "CPI is modestly softer than consensus.",
                            "triggers": ["Shelter cools"],
                            "invalidators": ["Energy rebounds"],
                        },
                        {
                            "name": "Bull",
                            "p": 0.3,
                            "description": "Disinflation broadens materially.",
                            "triggers": ["Goods prices fall"],
                            "invalidators": ["Services reaccelerate"],
                        },
                        {
                            "name": "Bear",
                            "p": 0.2,
                            "description": "Sticky services keep CPI hot.",
                            "triggers": ["Services stay firm"],
                            "invalidators": ["Shelter surprises lower"],
                        },
                    ],
                    "key_unknowns": ["Final shelter pass-through timing."],
                    "reasoning_summary": "Evidence and flow both lean toward a softer CPI print.",
                    "_meta": {"provider": "fake", "model": "synth-model"},
                },
            ],
        }

    async def complete(
        self,
        tier: TaskTier,
        messages: list[dict[str, str]],
        response_schema: type | None = None,
    ) -> dict[str, Any]:
        del messages, response_schema
        return self.responses[tier].pop(0)
