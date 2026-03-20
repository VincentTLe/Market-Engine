from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Protocol, TypeVar

from pydantic import BaseModel

from app.core.llm import LLMRouter, TaskTier
from app.scenario.output_schema import ScenarioNode, ScenarioOutput
from app.scenario.prompting import build_role_messages
from app.scenario.role_schemas import (
    BaseRateAgentOutput,
    CaseAgentOutput,
    CriticAgentOutput,
    EvidenceAgentOutput,
    SpecAgentOutput,
    SynthesizerAgentOutput,
)
from app.world_state.types import EvidenceItem, WorldState

RoleModelT = TypeVar("RoleModelT", bound=BaseModel)

# Keep the LLM context focused. Beyond the top eight evidence items, the signal
# density falls quickly while prompt cost rises linearly.
MAX_EVIDENCE_ITEMS_IN_PROMPT = 8

# LLMs occasionally return scenario weights that do not sum cleanly to 1.0.
# We renormalize them rather than rejecting an otherwise useful structured run.
MIN_SCENARIO_WEIGHT_TOTAL = 0.01


class SupportsScenarioRouter(Protocol):
    async def complete(
        self,
        tier: TaskTier,
        messages: list[dict[str, str]],
        response_schema: type[BaseModel] | None = None,
    ) -> dict[str, Any]: ...


def _strip_meta(payload: dict[str, Any]) -> tuple[dict[str, Any], dict[str, str]]:
    clean = dict(payload)
    meta = clean.pop("_meta", {})
    if not isinstance(meta, dict):
        return clean, {}
    provider = str(meta.get("provider", "unknown"))
    model = str(meta.get("model", "unknown"))
    return clean, {"provider": provider, "model": model}


def _evidence_payload(items: Sequence[EvidenceItem]) -> list[dict[str, Any]]:
    return [item.model_dump(mode="json") for item in items[:MAX_EVIDENCE_ITEMS_IN_PROMPT]]


def _build_flow_payload(world_state: WorldState) -> dict[str, Any] | None:
    if world_state.flow_signal is None:
        return None
    return world_state.flow_signal.model_dump(mode="json")


def _normalize_scenarios(
    scenarios: Sequence[ScenarioNode],
    *,
    default_summary: str,
    bull_case: CaseAgentOutput,
    bear_case: CaseAgentOutput,
) -> list[ScenarioNode]:
    if not scenarios:
        scenarios = [
            ScenarioNode(
                name="Base",
                p=0.34,
                description=default_summary,
                triggers=[],
                invalidators=[],
            ),
            ScenarioNode(
                name="Bull",
                p=0.33,
                description=bull_case.thesis,
                triggers=bull_case.triggers,
                invalidators=bull_case.invalidators,
            ),
            ScenarioNode(
                name="Bear",
                p=0.33,
                description=bear_case.thesis,
                triggers=bear_case.triggers,
                invalidators=bear_case.invalidators,
            ),
        ]

    total = sum(node.p for node in scenarios)
    if total < MIN_SCENARIO_WEIGHT_TOTAL:
        total = 1.0

    normalized: list[ScenarioNode] = []
    for index, node in enumerate(scenarios):
        normalized_probability = node.p / total
        # Keep rounding drift on the last branch so displayed weights still sum to 1.
        if index == len(scenarios) - 1:
            normalized_probability = 1 - sum(item.p for item in normalized)
        normalized.append(
            ScenarioNode(
                name=node.name,
                p=round(max(0.0, min(1.0, normalized_probability)), 3),
                description=node.description,
                triggers=list(node.triggers),
                invalidators=list(node.invalidators),
            )
        )
    return normalized


def _unique_strings(items: Sequence[str]) -> list[str]:
    deduped: list[str] = []
    seen: set[str] = set()
    for item in items:
        cleaned = item.strip()
        if not cleaned or cleaned in seen:
            continue
        deduped.append(cleaned)
        seen.add(cleaned)
    return deduped


def _filter_evidence_ids(
    evidence_ids: Sequence[str],
    *,
    allowed_ids: set[str],
) -> list[str]:
    return [
        evidence_id
        for evidence_id in _unique_strings(evidence_ids)
        if evidence_id in allowed_ids
    ]


class ScenarioEngine:
    def __init__(
        self,
        *,
        router: SupportsScenarioRouter | None = None,
    ) -> None:
        self.router = router or LLMRouter()

    async def _run_role(
        self,
        *,
        tier: TaskTier,
        prompt_name: str,
        response_schema: type[RoleModelT],
        payload: dict[str, Any],
    ) -> tuple[RoleModelT, dict[str, str], dict[str, Any]]:
        raw_output = await self.router.complete(
            tier,
            build_role_messages(prompt_name=prompt_name, payload=payload),
            response_schema=response_schema,
        )
        cleaned, meta = _strip_meta(raw_output)
        return response_schema.model_validate(cleaned), meta, cleaned

    async def _run_llm(
        self,
        world_state: WorldState,
        *,
        run_type: str,
        counterfactual_override: dict[str, Any] | None,
    ) -> ScenarioOutput:
        evidence_payload = _evidence_payload(world_state.evidence)
        available_evidence_ids = {
            evidence_item.evidence_id for evidence_item in world_state.evidence
        }
        market_payload = {
            "market_id": world_state.market_id,
            "question": world_state.question,
            "market_family": world_state.market_family,
            "market_probability": world_state.market_probability,
            "top_unknowns": list(world_state.top_unknowns),
            "summary": world_state.summary,
            "flow_signal": _build_flow_payload(world_state),
        }

        spec_output, spec_meta, spec_trace = await self._run_role(
            tier=TaskTier.EXTRACT,
            prompt_name="market_spec.md",
            response_schema=SpecAgentOutput,
            payload={
                **market_payload,
                "resolution_criteria": None,
                "market_metadata": {
                    "question": world_state.question,
                    "market_family": world_state.market_family,
                },
            },
        )

        evidence_output, evidence_meta, evidence_trace = await self._run_role(
            tier=TaskTier.REASON,
            prompt_name="evidence_ranker.md",
            response_schema=EvidenceAgentOutput,
            payload={
                **market_payload,
                "normalized_proposition": spec_output.normalized_proposition,
                "evidence_items": evidence_payload,
            },
        )
        evidence_output = evidence_output.model_copy(
            update={
                "ranked_evidence_ids": _filter_evidence_ids(
                    evidence_output.ranked_evidence_ids,
                    allowed_ids=available_evidence_ids,
                )
            }
        )
        evidence_trace = evidence_output.model_dump(mode="json")

        base_rate_output, base_rate_meta, base_rate_trace = await self._run_role(
            tier=TaskTier.REASON,
            prompt_name="base_rate.md",
            response_schema=BaseRateAgentOutput,
            payload={
                **market_payload,
                "normalized_proposition": spec_output.normalized_proposition,
                "entities": [entity.model_dump(mode="json") for entity in world_state.entities],
                "catalysts": [
                    catalyst.model_dump(mode="json") for catalyst in world_state.catalysts
                ],
            },
        )

        bull_output, bull_meta, bull_trace = await self._run_role(
            tier=TaskTier.REASON,
            prompt_name="bull_case.md",
            response_schema=CaseAgentOutput,
            payload={
                **market_payload,
                "normalized_proposition": spec_output.normalized_proposition,
                "world_state": world_state.model_dump(mode="json"),
                "ranked_evidence_ids": evidence_output.ranked_evidence_ids,
                "prior_probability": base_rate_output.prior_probability,
            },
        )
        bull_output = bull_output.model_copy(
            update={
                "supporting_evidence_ids": _filter_evidence_ids(
                    bull_output.supporting_evidence_ids,
                    allowed_ids=available_evidence_ids,
                )
            }
        )
        bull_trace = bull_output.model_dump(mode="json")

        bear_output, bear_meta, bear_trace = await self._run_role(
            tier=TaskTier.REASON,
            prompt_name="bear_case.md",
            response_schema=CaseAgentOutput,
            payload={
                **market_payload,
                "normalized_proposition": spec_output.normalized_proposition,
                "world_state": world_state.model_dump(mode="json"),
                "ranked_evidence_ids": evidence_output.ranked_evidence_ids,
                "prior_probability": base_rate_output.prior_probability,
            },
        )
        bear_output = bear_output.model_copy(
            update={
                "supporting_evidence_ids": _filter_evidence_ids(
                    bear_output.supporting_evidence_ids,
                    allowed_ids=available_evidence_ids,
                )
            }
        )
        bear_trace = bear_output.model_dump(mode="json")

        critic_output, critic_meta, critic_trace = await self._run_role(
            tier=TaskTier.SYNTHESIZE,
            prompt_name="critic.md",
            response_schema=CriticAgentOutput,
            payload={
                **market_payload,
                "spec": spec_trace,
                "evidence": evidence_trace,
                "base_rate": base_rate_trace,
                "bull_case": bull_trace,
                "bear_case": bear_trace,
            },
        )

        synthesizer_output, synthesizer_meta, synthesizer_trace = await self._run_role(
            tier=TaskTier.SYNTHESIZE,
            prompt_name="synthesizer.md",
            response_schema=SynthesizerAgentOutput,
            payload={
                **market_payload,
                "spec": spec_trace,
                "evidence": evidence_trace,
                "base_rate": base_rate_trace,
                "bull_case": bull_trace,
                "bear_case": bear_trace,
                "critic": critic_trace,
                "counterfactual_override": counterfactual_override,
            },
        )

        flow_context = evidence_output.flow_interpretation or (
            world_state.flow_signal.flow_narrative if world_state.flow_signal else None
        )
        normalized_scenarios = _normalize_scenarios(
            synthesizer_output.scenarios,
            default_summary=synthesizer_output.reasoning_summary,
            bull_case=bull_output,
            bear_case=bear_output,
        )
        evidence_ids_used = _unique_strings(
            [
                *evidence_output.ranked_evidence_ids,
                *bull_output.supporting_evidence_ids,
                *bear_output.supporting_evidence_ids,
            ]
        )
        key_unknowns = _unique_strings(
            [
                *synthesizer_output.key_unknowns,
                *critic_output.missing_evidence,
                *world_state.top_unknowns,
            ]
        )
        change_my_mind = _unique_strings(
            [
                *critic_output.change_my_mind,
                *critic_output.assumption_failures,
            ]
        )

        return ScenarioOutput(
            market_id=world_state.market_id,
            run_type="counterfactual" if run_type == "counterfactual" else "normal",
            engine_probability=synthesizer_output.engine_probability,
            market_probability=world_state.market_probability,
            delta=round(
                synthesizer_output.engine_probability - world_state.market_probability,
                3,
            ),
            confidence_band=synthesizer_output.confidence_band,
            flow_context=flow_context,
            scenarios=normalized_scenarios,
            key_unknowns=key_unknowns,
            change_my_mind=change_my_mind,
            evidence_ids_used=evidence_ids_used,
            models_used={
                "spec": f"{spec_meta['provider']}:{spec_meta['model']}",
                "evidence": f"{evidence_meta['provider']}:{evidence_meta['model']}",
                "base_rate": f"{base_rate_meta['provider']}:{base_rate_meta['model']}",
                "bull": f"{bull_meta['provider']}:{bull_meta['model']}",
                "bear": f"{bear_meta['provider']}:{bear_meta['model']}",
                "critic": f"{critic_meta['provider']}:{critic_meta['model']}",
                "synthesizer": f"{synthesizer_meta['provider']}:{synthesizer_meta['model']}",
            },
            trace_json={
                "spec": spec_trace,
                "evidence": evidence_trace,
                "base_rate": base_rate_trace,
                "bull": bull_trace,
                "bear": bear_trace,
                "critic": critic_trace,
                "synthesizer": synthesizer_trace,
                "reasoning_summary": synthesizer_output.reasoning_summary,
                "counterfactual_override": counterfactual_override,
            },
        )

    async def run(
        self,
        world_state: WorldState,
        *,
        run_type: str = "normal",
        counterfactual_override: dict[str, Any] | None = None,
    ) -> ScenarioOutput:
        return await self._run_llm(
            world_state,
            run_type=run_type,
            counterfactual_override=counterfactual_override,
        )
