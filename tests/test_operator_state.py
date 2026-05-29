from dataclasses import FrozenInstanceError
import pytest

from tradey.agents.schemas import AgentSignal, PipelineOutput
from tradey.models import AccountSnapshot, OrderIntent, PositionSnapshot, QuoteSnapshot
from tradey.operator_state import build_operator_dashboard_state


def _quote() -> QuoteSnapshot:
    return QuoteSnapshot(
        symbol="MY.1155",
        last_price=10.0,
        open_price=9.8,
        high_price=10.2,
        low_price=9.7,
        prev_close_price=9.9,
    )


def _pipeline() -> PipelineOutput:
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
        risk_approved=True,
        risk_reasoning="Risk constraints satisfied.",
        final_action="BUY",
    )


def _intent() -> OrderIntent:
    return OrderIntent(
        idempotency_key="intent-key",
        created_at_utc="2026-05-29T00:00:00+00:00",
        mode="SIMULATE",
        symbol="MY.1155",
        side="BUY",
        quantity=100,
        reference_price=10.0,
        risk_reasoning="Risk constraints satisfied.",
        signal_summary="technical:BUY:0.70",
    )


def test_build_operator_dashboard_state_maps_domain_models() -> None:
    account = AccountSnapshot(
        account_id="12345",
        currency="MYR",
        total_assets=100000.0,
        cash=20000.0,
        market_value=80000.0,
    )
    positions = [
        PositionSnapshot(
            symbol="MY.1155",
            quantity=100.0,
            market_value=1000.0,
            unrealized_pl=50.0,
        )
    ]
    events = [
        {"ts": f"2026-05-29T00:00:0{i}Z", "event": f"evt_{i}", "payload": {"v": i}}
        for i in range(7)
    ]

    state = build_operator_dashboard_state(
        mode="SIMULATE",
        quote=_quote(),
        pipeline_output=_pipeline(),
        recent_events=events,
        account_snapshot=account,
        positions=positions,
        order_intent=_intent(),
    )

    assert state.mode == "SIMULATE"
    assert state.quote.symbol == "MY.1155"
    assert state.risk.final_action == "BUY"
    assert state.risk.approved is True
    assert len(state.signals) == 1
    assert state.signals[0].agent_name == "technical"
    assert state.account is not None
    assert state.account.account_id == "12345"
    assert len(state.positions) == 1
    assert state.positions[0].symbol == "MY.1155"
    assert state.order_intent is not None
    assert state.order_intent.idempotency_key == "intent-key"
    assert len(state.recent_events) == 5
    assert state.recent_events[0].name == "evt_2"
    assert state.recent_events[-1].name == "evt_6"
    assert state.reconciliation is None


def test_build_operator_dashboard_state_maps_broker_reconciliation_status() -> None:
    events = [
        {"ts": "2026-05-29T00:00:00Z", "event": "quote_snapshot", "payload": {"symbol": "MY.1155"}},
        {
            "ts": "2026-05-29T00:00:01Z",
            "event": "broker_reconciliation",
            "payload": {
                "generated_at_utc": "2026-05-29T00:00:01Z",
                "pending_count": 2,
                "matched_count": 1,
                "missing_count": 1,
                "stale_missing_count": 0,
                "orphan_broker_count": 0,
            },
        },
    ]

    state = build_operator_dashboard_state(
        mode="REAL",
        quote=_quote(),
        pipeline_output=_pipeline(),
        recent_events=events,
    )

    assert state.reconciliation is not None
    assert state.reconciliation.status == "PENDING_MATCH"
    assert state.reconciliation.generated_at_utc == "2026-05-29T00:00:01Z"
    assert state.reconciliation.pending_count == 2
    assert state.reconciliation.matched_count == 1
    assert state.reconciliation.missing_count == 1
    assert state.reconciliation.stale_missing_count == 0
    assert state.reconciliation.orphan_broker_count == 0


def test_build_operator_dashboard_state_maps_broker_reconciliation_error() -> None:
    events = [
        {
            "ts": "2026-05-29T00:00:02Z",
            "event": "broker_reconciliation_error",
            "payload": {"reason": "timeout", "pending_count": 3},
        }
    ]

    state = build_operator_dashboard_state(
        mode="REAL",
        quote=_quote(),
        pipeline_output=_pipeline(),
        recent_events=events,
    )

    assert state.reconciliation is not None
    assert state.reconciliation.status == "ERROR"
    assert state.reconciliation.reason == "timeout"
    assert state.reconciliation.pending_count == 3
    assert state.reconciliation.generated_at_utc == "2026-05-29T00:00:02Z"


def test_operator_dashboard_state_is_immutable() -> None:
    state = build_operator_dashboard_state(
        mode="SIMULATE",
        quote=_quote(),
        pipeline_output=_pipeline(),
        recent_events=[],
    )

    try:
        state.mode = "REAL"
    except FrozenInstanceError:
        pass
    else:
        raise AssertionError("OperatorDashboardState must be immutable")


def test_build_operator_dashboard_state_with_optional_fields_unset() -> None:
    state = build_operator_dashboard_state(
        mode="SIMULATE",
        quote=_quote(),
        pipeline_output=_pipeline(),
        recent_events=[{"ts": None, "event": None, "payload": {"z": 1, "a": 2}}],
        account_snapshot=None,
        positions=None,
        order_intent=None,
    )

    assert state.account is None
    assert state.positions == ()
    assert state.order_intent is None
    assert state.recent_events[0].ts == ""
    assert state.recent_events[0].name == ""
    assert state.recent_events[0].payload == '{"a": 2, "z": 1}'


def test_build_operator_dashboard_state_rejects_invalid_mode() -> None:
    with pytest.raises(ValueError, match="Invalid mode"):
        build_operator_dashboard_state(
            mode="INVALID",
            quote=_quote(),
            pipeline_output=_pipeline(),
            recent_events=[],
        )


def test_build_operator_dashboard_state_tolerates_malformed_events() -> None:
    class _PayloadObject:
        def __str__(self) -> str:
            return "payload-object"

    state = build_operator_dashboard_state(
        mode="SIMULATE",
        quote=_quote(),
        pipeline_output=_pipeline(),
        recent_events=[
            123,
            {"ts": "2026-05-29T00:00:00Z", "event": "x", "payload": {"k": _PayloadObject()}},
        ],
    )

    assert len(state.recent_events) == 2
    assert state.recent_events[0].ts == ""
    assert state.recent_events[0].name == ""
    assert state.recent_events[0].payload == "{}"
    assert state.recent_events[1].name == "x"
    assert state.recent_events[1].payload == '{"k": "<unserializable:_PayloadObject>"}'


def test_build_operator_dashboard_state_redacts_sensitive_payload_keys() -> None:
    state = build_operator_dashboard_state(
        mode="SIMULATE",
        quote=_quote(),
        pipeline_output=_pipeline(),
        recent_events=[
            {
                "ts": "2026-05-29T00:00:00Z",
                "event": "auth_event",
                "payload": {
                    "api_token": "should-not-appear",
                    "nested": {"password": "hidden"},
                    "ok": "visible",
                },
            }
        ],
    )

    payload = state.recent_events[0].payload
    assert "should-not-appear" not in payload
    assert "hidden" not in payload
    assert payload == '{"api_token": "<redacted>", "nested": {"password": "<redacted>"}, "ok": "visible"}'
