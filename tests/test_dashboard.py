from io import StringIO

from rich.console import Console

from tradey.agents.schemas import PipelineOutput
from tradey.dashboard import render_dashboard, render_operator_dashboard
from tradey.models import AccountSnapshot, OrderIntent, PositionSnapshot, QuoteSnapshot
from tradey.operator_state import build_operator_dashboard_state


def test_render_dashboard_outputs_mode_banner() -> None:
    capture = StringIO()
    console = Console(file=capture, force_terminal=False, width=140)

    quote = QuoteSnapshot(
        symbol="MY.1155",
        last_price=10.0,
        open_price=9.8,
        high_price=10.2,
        low_price=9.7,
        prev_close_price=9.9,
    )
    pipeline = PipelineOutput(
        signals=[],
        risk_approved=False,
        risk_reasoning="No signal",
        final_action="BLOCKED",
    )

    render_dashboard(quote, "SIMULATE", pipeline, [], console=console)

    output = capture.getvalue()
    assert "SIMULATING (PAPER TRADE)" in output
    assert "Quote" in output
    assert "Risk" in output


def test_render_dashboard_shows_order_intent_panel_when_present() -> None:
    capture = StringIO()
    console = Console(file=capture, force_terminal=False, width=160)

    quote = QuoteSnapshot(
        symbol="MY.1155",
        last_price=10.0,
        open_price=9.8,
        high_price=10.2,
        low_price=9.7,
        prev_close_price=9.9,
    )
    pipeline = PipelineOutput(
        signals=[],
        risk_approved=True,
        risk_reasoning="Risk constraints satisfied.",
        final_action="BUY",
    )
    order_intent = OrderIntent(
        idempotency_key="abc123intentkey",
        created_at_utc="2026-05-29T00:00:00+00:00",
        mode="SIMULATE",
        symbol="MY.1155",
        side="BUY",
        quantity=100,
        reference_price=10.0,
        risk_reasoning="Risk constraints satisfied.",
        signal_summary="technical:BUY:0.70",
    )

    render_dashboard(
        quote,
        "SIMULATE",
        pipeline,
        [],
        order_intent=order_intent,
        console=console,
    )

    output = capture.getvalue()
    assert "Order Intent" in output
    assert "abc123intentkey" in output


def test_render_dashboard_shows_account_and_positions_when_present() -> None:
    capture = StringIO()
    console = Console(file=capture, force_terminal=False, width=180)

    quote = QuoteSnapshot(
        symbol="MY.1155",
        last_price=10.0,
        open_price=9.8,
        high_price=10.2,
        low_price=9.7,
        prev_close_price=9.9,
    )
    pipeline = PipelineOutput(
        signals=[],
        risk_approved=True,
        risk_reasoning="Risk constraints satisfied.",
        final_action="BUY",
    )
    account_snapshot = AccountSnapshot(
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

    render_dashboard(
        quote,
        "SIMULATE",
        pipeline,
        [],
        account_snapshot=account_snapshot,
        positions=positions,
        console=console,
    )

    output = capture.getvalue()
    assert "Account" in output
    assert "Positions" in output
    assert "12345" in output
    assert "MY.1155" in output


def test_render_operator_dashboard_with_state_contract() -> None:
    capture = StringIO()
    console = Console(file=capture, force_terminal=False, width=180)

    quote = QuoteSnapshot(
        symbol="MY.1155",
        last_price=10.0,
        open_price=9.8,
        high_price=10.2,
        low_price=9.7,
        prev_close_price=9.9,
    )
    pipeline = PipelineOutput(
        signals=[],
        risk_approved=False,
        risk_reasoning="No signal",
        final_action="BLOCKED",
    )

    state = build_operator_dashboard_state(
        mode="SIMULATE",
        quote=quote,
        pipeline_output=pipeline,
        recent_events=[{"ts": "2026-05-29T00:00:00Z", "event": "run_mode", "payload": {"mode": "SIMULATE"}}],
    )

    render_operator_dashboard(state, console=console)

    output = capture.getvalue()
    assert "Tradey Dashboard" in output
    assert "SIMULATING (PAPER TRADE)" in output
    assert "run_mode" in output


def test_render_operator_dashboard_shows_reconciliation_panel() -> None:
    capture = StringIO()
    console = Console(file=capture, force_terminal=False, width=180)

    quote = QuoteSnapshot(
        symbol="MY.1155",
        last_price=10.0,
        open_price=9.8,
        high_price=10.2,
        low_price=9.7,
        prev_close_price=9.9,
    )
    pipeline = PipelineOutput(
        signals=[],
        risk_approved=True,
        risk_reasoning="Risk constraints satisfied.",
        final_action="BUY",
    )

    state = build_operator_dashboard_state(
        mode="REAL",
        quote=quote,
        pipeline_output=pipeline,
        recent_events=[
            {
                "ts": "2026-05-29T00:00:10Z",
                "event": "broker_reconciliation",
                "payload": {
                    "generated_at_utc": "2026-05-29T00:00:10Z",
                    "pending_count": 1,
                    "matched_count": 0,
                    "missing_count": 1,
                    "stale_missing_count": 0,
                    "orphan_broker_count": 0,
                },
            }
        ],
    )

    render_operator_dashboard(state, console=console)

    output = capture.getvalue()
    assert "Broker Reconciliation" in output
    assert "PENDING_MATCH" in output
    assert "2026-05-29T00:00:10Z" in output


def test_render_operator_dashboard_shows_reconciliation_error_reason() -> None:
    capture = StringIO()
    console = Console(file=capture, force_terminal=False, width=180)

    quote = QuoteSnapshot(
        symbol="MY.1155",
        last_price=10.0,
        open_price=9.8,
        high_price=10.2,
        low_price=9.7,
        prev_close_price=9.9,
    )
    pipeline = PipelineOutput(
        signals=[],
        risk_approved=True,
        risk_reasoning="Risk constraints satisfied.",
        final_action="BUY",
    )

    state = build_operator_dashboard_state(
        mode="REAL",
        quote=quote,
        pipeline_output=pipeline,
        recent_events=[
            {
                "ts": "2026-05-29T00:00:20Z",
                "event": "broker_reconciliation_error",
                "payload": {"reason": "query timeout", "pending_count": 2},
            }
        ],
    )

    render_operator_dashboard(state, console=console)

    output = capture.getvalue()
    assert "Broker Reconciliation" in output
    assert "ERROR" in output
    assert "query timeout" in output
