from datetime import UTC, datetime, timedelta

from app.flow.analyzer import analyze_flow
from app.flow.classifier import classify_flow
from app.flow.types import OrderBookLevel, OrderBookSnapshot, TradePrint


def test_flow_analysis_detects_elevated_informed_buying() -> None:
    now = datetime.now(UTC)
    history = [
        OrderBookSnapshot(
            market_id="m1",
            observed_at=now - timedelta(hours=3),
            best_bid=0.53,
            best_ask=0.58,
            bids=[OrderBookLevel(price=0.53, size=40)],
            asks=[OrderBookLevel(price=0.58, size=45)],
            window_volume_usd=800,
        ),
        OrderBookSnapshot(
            market_id="m1",
            observed_at=now - timedelta(hours=2),
            best_bid=0.54,
            best_ask=0.59,
            bids=[OrderBookLevel(price=0.54, size=50)],
            asks=[OrderBookLevel(price=0.59, size=55)],
            window_volume_usd=950,
        ),
    ]
    snapshot = OrderBookSnapshot(
        market_id="m1",
        observed_at=now,
        best_bid=0.60,
        best_ask=0.61,
        bids=[OrderBookLevel(price=0.60, size=120), OrderBookLevel(price=0.59, size=90)],
        asks=[OrderBookLevel(price=0.61, size=60), OrderBookLevel(price=0.62, size=25)],
        window_volume_usd=3600,
    )
    trades = [
        TradePrint(price=0.61, size=1200, side="buy", traded_at=now - timedelta(minutes=20)),
        TradePrint(price=0.60, size=900, side="buy", traded_at=now - timedelta(minutes=15)),
        TradePrint(price=0.60, size=100, side="sell", traded_at=now - timedelta(minutes=10)),
    ]

    signal = analyze_flow(
        snapshot=snapshot,
        history=history,
        trades=trades,
        large_trade_threshold_usd=500,
    )
    classification = classify_flow(signal)

    assert signal.volume_regime == "spike"
    assert signal.spread_regime == "tight"
    assert signal.information_arrival is True
    assert classification.label == "informed"
