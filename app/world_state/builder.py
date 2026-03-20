from __future__ import annotations

from app.flow.types import FlowSignal
from app.world_state.extractors import extract_claims, extract_entities
from app.world_state.scoring import rank_evidence
from app.world_state.types import Catalyst, EvidenceItem, WorldState

CATALYST_KEYWORDS = {"cpi", "earnings", "fomc", "meeting", "release", "vote", "hearing"}


def _derive_catalysts(
    evidence_items: list[EvidenceItem],
    *,
    horizon_days: int,
) -> list[Catalyst]:
    catalysts: list[Catalyst] = []
    for item in evidence_items:
        lowered = f"{item.title} {item.summary or ''}".lower()
        if any(keyword in lowered for keyword in CATALYST_KEYWORDS):
            catalysts.append(
                Catalyst(
                    name=item.title,
                    description=item.summary,
                    horizon_days=horizon_days,
                )
            )
        if len(catalysts) >= 5:
            break
    return catalysts


def _build_summary(
    *,
    question: str,
    evidence_items: list[EvidenceItem],
    flow_signal: FlowSignal | None,
) -> str:
    headline = evidence_items[0].title if evidence_items else "No external evidence yet."
    flow_text = flow_signal.flow_narrative if flow_signal else "No flow signal available."
    return f"{question} Top evidence: {headline} Flow: {flow_text}"


def build_world_state(
    *,
    market_id: str,
    question: str,
    market_family: str,
    market_probability: float,
    evidence_items: list[EvidenceItem],
    flow_signal: FlowSignal | None,
    catalyst_horizon_days: int,
    evidence_decay_hours: int,
) -> WorldState:
    ranked_evidence = rank_evidence(evidence_items, decay_hours=evidence_decay_hours)
    entities = extract_entities(ranked_evidence)
    claims = extract_claims(ranked_evidence)
    catalysts = _derive_catalysts(ranked_evidence, horizon_days=catalyst_horizon_days)

    top_unknowns: list[str] = []
    if not ranked_evidence:
        top_unknowns.append("No evidence has been ingested for this market yet.")
    if flow_signal is None:
        top_unknowns.append("No orderbook flow signal is attached to this market yet.")
    if not catalysts:
        top_unknowns.append("No obvious near-term catalyst has been extracted.")

    return WorldState(
        market_id=market_id,
        question=question,
        market_family=market_family,
        market_probability=market_probability,
        flow_signal=flow_signal,
        entities=entities,
        claims=claims,
        catalysts=catalysts,
        evidence=ranked_evidence,
        top_unknowns=top_unknowns,
        summary=_build_summary(
            question=question,
            evidence_items=ranked_evidence,
            flow_signal=flow_signal,
        ),
    )
