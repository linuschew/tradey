from dataclasses import FrozenInstanceError

import pytest

from tradey.agents.schemas import AgentSignal, PipelineOutput
from tradey.execution.order_intent import build_order_intent
from tradey.models import QuoteSnapshot, TradingConfig


def _trading() -> TradingConfig:
    return TradingConfig(
        watch_symbol="MY.1155",
        max_position_value_rm=20000.0,
        max_daily_loss_rm=500.0,
        require_manual_approval_live=True,
        lot_size=100,
        quote_timeout_seconds=8.0,
    )


def _quote(price: float = 10.0) -> QuoteSnapshot:
    return QuoteSnapshot(
        symbol="MY.1155",
        last_price=price,
        open_price=9.8,
        high_price=10.2,
        low_price=9.7,
        prev_close_price=9.9,
    )


def _pipeline(action: str = "BUY", risk_approved: bool = True) -> PipelineOutput:
    return PipelineOutput(
        signals=[
            AgentSignal(
                agent_name="technical",
                direction="BUY",
                confidence=0.7,
                reasoning="Momentum positive",
                timestamp="2026-05-29T00:00:00+00:00",
            )
        ],
        risk_approved=risk_approved,
        risk_reasoning="Risk constraints satisfied.",
        final_action=action,
    )


def test_build_order_intent_returns_immutable_intent_for_actionable_signal() -> None:
    intent = build_order_intent(
        _quote(),
        _pipeline(action="BUY", risk_approved=True),
        _trading(),
        "SIMULATE",
        created_at_utc="2026-05-29T00:00:00+00:00",
    )

    assert intent is not None
    assert intent.side == "BUY"
    assert intent.quantity == 100
    assert intent.reference_price == 10.0

    with pytest.raises(FrozenInstanceError):
        intent.side = "SELL"


def test_build_order_intent_returns_none_when_not_actionable() -> None:
    hold_intent = build_order_intent(
        _quote(),
        _pipeline(action="HOLD", risk_approved=True),
        _trading(),
        "SIMULATE",
    )
    blocked_intent = build_order_intent(
        _quote(),
        _pipeline(action="BLOCKED", risk_approved=False),
        _trading(),
        "SIMULATE",
    )

    assert hold_intent is None
    assert blocked_intent is None


def test_order_intent_idempotency_key_is_deterministic_for_same_payload() -> None:
    intent_one = build_order_intent(
        _quote(price=10.1),
        _pipeline(action="BUY", risk_approved=True),
        _trading(),
        "SIMULATE",
        created_at_utc="2026-05-29T00:00:00+00:00",
    )
    intent_two = build_order_intent(
        _quote(price=10.1),
        _pipeline(action="BUY", risk_approved=True),
        _trading(),
        "SIMULATE",
        created_at_utc="2026-05-29T00:01:00+00:00",
    )
    intent_three = build_order_intent(
        _quote(price=10.2),
        _pipeline(action="BUY", risk_approved=True),
        _trading(),
        "SIMULATE",
        created_at_utc="2026-05-29T00:02:00+00:00",
    )

    assert intent_one is not None
    assert intent_two is not None
    assert intent_three is not None
    assert intent_one.idempotency_key == intent_two.idempotency_key
    assert intent_one.idempotency_key != intent_three.idempotency_key
