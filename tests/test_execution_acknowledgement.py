from tradey.execution.acknowledgement import (
    STATE_LIVE_AUTO_APPROVED_PENDING_BROKER,
    STATE_LIVE_PENDING_MANUAL_APPROVAL,
    STATE_SIMULATE_ACCEPTED,
    build_execution_acknowledgement,
)
from tradey.models import OrderIntent


def _order_intent() -> OrderIntent:
    return OrderIntent(
        idempotency_key="intent-key",
        created_at_utc="2026-05-29T00:00:00+00:00",
        mode="SIMULATE",
        symbol="MY.1155",
        side="BUY",
        quantity=100,
        reference_price=10.0,
        risk_reasoning="ok",
        signal_summary="technical:BUY:0.70",
    )


def test_build_execution_acknowledgement_returns_none_without_order_intent() -> None:
    assert build_execution_acknowledgement(None, mode="SIMULATE", manual_approval_required=False) is None


def test_build_execution_acknowledgement_for_simulate_mode() -> None:
    ack = build_execution_acknowledgement(
        _order_intent(),
        mode="SIMULATE",
        manual_approval_required=False,
    )

    assert ack is not None
    assert ack.state == STATE_SIMULATE_ACCEPTED
    assert ack.mode == "SIMULATE"


def test_build_execution_acknowledgement_for_real_mode_manual_gate() -> None:
    ack = build_execution_acknowledgement(
        _order_intent(),
        mode="REAL",
        manual_approval_required=True,
    )

    assert ack is not None
    assert ack.state == STATE_LIVE_PENDING_MANUAL_APPROVAL
    assert ack.mode == "REAL"


def test_build_execution_acknowledgement_for_real_mode_without_manual_gate() -> None:
    ack = build_execution_acknowledgement(
        _order_intent(),
        mode="REAL",
        manual_approval_required=False,
    )

    assert ack is not None
    assert ack.state == STATE_LIVE_AUTO_APPROVED_PENDING_BROKER
    assert ack.mode == "REAL"
