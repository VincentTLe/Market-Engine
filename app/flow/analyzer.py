from __future__ import annotations

from collections.abc import Sequence
from statistics import median
from typing import Literal

from app.flow.types import FlowSignal, OrderBookSnapshot, TradePrint

# Binary markets usually quote around a 0-1 price range, so 10_000 converts
# raw spread fractions into basis points for easier human comparison.
BASIS_POINTS_PER_UNIT = 10_000

# Around 50 bps of spread is a reasonable heuristic for a "tight" binary
# market: participants can update views cheaply, so price is more likely to
# reflect active information processing than pure illiquidity.
DEFAULT_TIGHT_SPREAD_BPS = 50.0

# Around 200 bps means the market is paying a visibly large uncertainty or
# inventory premium. Above this level, we treat the tape as meaningfully wide.
DEFAULT_WIDE_SPREAD_BPS = 200.0

# Volume regimes are defined against the median recent window volume:
# below 0.5x is quiet, above 1.5x is elevated, and above 3x is a spike.
# These cutoffs are intentionally coarse because microstructure data is noisy.
QUIET_VOLUME_RATIO_THRESHOLD = 0.5
ELEVATED_VOLUME_RATIO_THRESHOLD = 1.5
SPIKE_VOLUME_RATIO_THRESHOLD = 3.0

# Relative spread regimes compare the current spread to the recent baseline.
# 0.75x captures meaningful compression; 1.5x captures meaningful widening.
TIGHT_SPREAD_BASELINE_MULTIPLIER = 0.75
WIDE_SPREAD_BASELINE_MULTIPLIER = 1.5

# Imbalance thresholds are deliberately conservative. Below 0.2 we avoid
# calling the book directional; above 0.4 we call it strong pressure.
MODERATE_IMBALANCE_THRESHOLD = 0.2
STRONG_IMBALANCE_THRESHOLD = 0.4

# If more than half of recent notional comes from trades above the configured
# threshold, we label flow as large-trade dominated.
LARGE_TRADE_DOMINANCE_THRESHOLD = 0.5

# Default large-trade threshold stays aligned with the documented macro family
# baseline. Family-specific configs can override this at runtime.
DEFAULT_LARGE_TRADE_THRESHOLD_USD = 500.0

INFORMATION_ARRIVAL_VOLUME_REGIMES = frozenset({"elevated", "spike"})
VolumeRegime = Literal["quiet", "normal", "elevated", "spike"]
SpreadRegime = Literal["tight", "normal", "wide"]


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def compute_spread_bps(best_bid: float, best_ask: float) -> float:
    mid = (best_bid + best_ask) / 2
    if mid <= 0:
        return 0.0
    return max(0.0, ((best_ask - best_bid) / mid) * BASIS_POINTS_PER_UNIT)


def compute_bid_ask_imbalance(snapshot: OrderBookSnapshot) -> float:
    bid_volume = sum(level.size for level in snapshot.bids)
    ask_volume = sum(level.size for level in snapshot.asks)
    total_volume = bid_volume + ask_volume
    if total_volume == 0:
        return 0.0
    return _clamp((bid_volume - ask_volume) / total_volume, -1.0, 1.0)


def compute_large_trade_ratio(trades: Sequence[TradePrint], threshold_usd: float) -> float:
    total_notional = sum(trade.notional_usd for trade in trades)
    if total_notional == 0:
        return 0.0
    large_notional = sum(
        trade.notional_usd for trade in trades if trade.notional_usd >= threshold_usd
    )
    return _clamp(large_notional / total_notional, 0.0, 1.0)


def compute_volume_regime(
    current_volume_usd: float,
    history: Sequence[OrderBookSnapshot],
) -> VolumeRegime:
    historical = [
        snapshot.window_volume_usd for snapshot in history if snapshot.window_volume_usd > 0
    ]
    if not historical:
        if current_volume_usd == 0:
            return "quiet"
        return "normal"

    baseline = median(historical)
    if baseline <= 0:
        return "normal"
    ratio = current_volume_usd / baseline
    if ratio < QUIET_VOLUME_RATIO_THRESHOLD:
        return "quiet"
    if ratio < ELEVATED_VOLUME_RATIO_THRESHOLD:
        return "normal"
    if ratio < SPIKE_VOLUME_RATIO_THRESHOLD:
        return "elevated"
    return "spike"


def compute_spread_regime(
    current_spread_bps: float,
    history: Sequence[OrderBookSnapshot],
) -> SpreadRegime:
    historical = [
        compute_spread_bps(snapshot.best_bid, snapshot.best_ask)
        for snapshot in history
        if snapshot.best_bid > 0 and snapshot.best_ask > 0
    ]
    if not historical:
        if current_spread_bps <= DEFAULT_TIGHT_SPREAD_BPS:
            return "tight"
        if current_spread_bps >= DEFAULT_WIDE_SPREAD_BPS:
            return "wide"
        return "normal"

    baseline = median(historical)
    if current_spread_bps <= baseline * TIGHT_SPREAD_BASELINE_MULTIPLIER:
        return "tight"
    if current_spread_bps >= baseline * WIDE_SPREAD_BASELINE_MULTIPLIER:
        return "wide"
    return "normal"


def narrate_flow(
    *,
    bid_ask_imbalance: float,
    large_trade_ratio: float,
    volume_regime: VolumeRegime,
    spread_regime: SpreadRegime,
    information_arrival: bool,
) -> str:
    directional_side = "YES" if bid_ask_imbalance >= 0 else "NO"
    directional_strength = abs(bid_ask_imbalance)
    if directional_strength >= STRONG_IMBALANCE_THRESHOLD:
        pressure = "strong"
    elif directional_strength >= MODERATE_IMBALANCE_THRESHOLD:
        pressure = "moderate"
    else:
        pressure = "balanced"

    if large_trade_ratio >= LARGE_TRADE_DOMINANCE_THRESHOLD:
        large_flow = "large-trade dominated"
    else:
        large_flow = "mixed-size flow"

    arrival_text = " with fresh information likely arriving" if information_arrival else ""
    return (
        f"{pressure.capitalize()} {directional_side}-side pressure, {large_flow}, "
        f"{volume_regime} volume, and a {spread_regime} spread{arrival_text}."
    )


def analyze_flow(
    *,
    snapshot: OrderBookSnapshot,
    history: Sequence[OrderBookSnapshot] = (),
    trades: Sequence[TradePrint] = (),
    large_trade_threshold_usd: float = DEFAULT_LARGE_TRADE_THRESHOLD_USD,
) -> FlowSignal:
    spread_bps = compute_spread_bps(snapshot.best_bid, snapshot.best_ask)
    bid_ask_imbalance = compute_bid_ask_imbalance(snapshot)
    large_trade_ratio = compute_large_trade_ratio(trades, large_trade_threshold_usd)
    volume_regime = compute_volume_regime(snapshot.window_volume_usd, history)
    spread_regime = compute_spread_regime(spread_bps, history)

    # We only call this "information arrival" when activity increases while
    # trading costs compress. High volume with a wide spread often means stress,
    # not clearer information.
    information_arrival = (
        volume_regime in INFORMATION_ARRIVAL_VOLUME_REGIMES and spread_regime == "tight"
    )

    return FlowSignal(
        market_id=snapshot.market_id,
        observed_at=snapshot.observed_at,
        spread_bps=round(spread_bps, 2),
        bid_ask_imbalance=round(bid_ask_imbalance, 3),
        large_trade_ratio=round(large_trade_ratio, 3),
        volume_regime=volume_regime,
        spread_regime=spread_regime,
        information_arrival=information_arrival,
        flow_narrative=narrate_flow(
            bid_ask_imbalance=bid_ask_imbalance,
            large_trade_ratio=large_trade_ratio,
            volume_regime=volume_regime,
            spread_regime=spread_regime,
            information_arrival=information_arrival,
        ),
        diagnostic={
            "trade_count": len(trades),
            "history_points": len(history),
            "window_volume_usd": snapshot.window_volume_usd,
            "large_trade_threshold_usd": large_trade_threshold_usd,
        },
    )
