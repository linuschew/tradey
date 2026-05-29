from __future__ import annotations

import argparse
from datetime import datetime
from typing import Iterable

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from tradey.agents.schemas import PipelineOutput
from tradey.connectors.moomoo_quote import to_log_dict
from tradey.models import AccountSnapshot, OrderIntent, PositionSnapshot, QuoteSnapshot
from tradey.operator_state import OperatorDashboardState, build_operator_dashboard_state


def _mode_banner(mode: str) -> Text:
    if mode == "REAL":
        return Text("LIVE TRADING", style="bold white on red")
    return Text("SIMULATING (PAPER TRADE)", style="bold black on green")


def _signal_table(state: OperatorDashboardState) -> Table:
    table = Table(title="Agent Signals", expand=True)
    table.add_column("Agent", justify="left")
    table.add_column("Action", justify="center")
    table.add_column("Confidence", justify="right")
    table.add_column("Reasoning", justify="left")

    for signal in state.signals:
        table.add_row(
            signal.agent_name,
            signal.action,
            f"{signal.confidence:.2f}",
            signal.reasoning,
        )

    if not state.signals:
        table.add_row("-", "BLOCKED", "0.00", "No advisory signal produced.")

    return table


def render_operator_dashboard(state: OperatorDashboardState, console: Console | None = None) -> None:
    active_console = console or Console()

    quote_table = Table(title="Quote", expand=True)
    quote_table.add_column("Symbol")
    quote_table.add_column("Last", justify="right")
    quote_table.add_column("Open", justify="right")
    quote_table.add_column("High", justify="right")
    quote_table.add_column("Low", justify="right")
    quote_table.add_column("Prev Close", justify="right")
    quote_table.add_row(
        state.quote.symbol,
        f"{state.quote.last_price:.4f}",
        f"{state.quote.open_price:.4f}",
        f"{state.quote.high_price:.4f}",
        f"{state.quote.low_price:.4f}",
        f"{state.quote.prev_close_price:.4f}",
    )

    risk_table = Table(title="Risk", expand=True)
    risk_table.add_column("Approved")
    risk_table.add_column("Final Action")
    risk_table.add_column("Reason")
    risk_table.add_row(
        "YES" if state.risk.approved else "NO",
        state.risk.final_action,
        state.risk.reason,
    )

    account_table = Table(title="Account", expand=True)
    account_table.add_column("Account ID")
    account_table.add_column("Currency")
    account_table.add_column("Total Assets", justify="right")
    account_table.add_column("Cash", justify="right")
    account_table.add_column("Market Value", justify="right")
    if state.account is None:
        account_table.add_row("-", "-", "-", "-", "Not loaded")
    else:
        account_table.add_row(
            state.account.account_id,
            state.account.currency,
            "-" if state.account.total_assets is None else f"{state.account.total_assets:.2f}",
            "-" if state.account.cash is None else f"{state.account.cash:.2f}",
            "-" if state.account.market_value is None else f"{state.account.market_value:.2f}",
        )

    positions_table = Table(title="Positions", expand=True)
    positions_table.add_column("Symbol")
    positions_table.add_column("Quantity", justify="right")
    positions_table.add_column("Market Value", justify="right")
    positions_table.add_column("Unrealized P/L", justify="right")
    if not state.positions:
        positions_table.add_row("-", "-", "-", "No open positions")
    else:
        for position in state.positions[:10]:
            positions_table.add_row(
                position.symbol,
                f"{position.quantity:.2f}",
                "-" if position.market_value is None else f"{position.market_value:.2f}",
                "-" if position.unrealized_pl is None else f"{position.unrealized_pl:.2f}",
            )

    intent_table = Table(title="Order Intent", expand=True)
    intent_table.add_column("Side")
    intent_table.add_column("Quantity", justify="right")
    intent_table.add_column("Ref Price", justify="right")
    intent_table.add_column("Idempotency Key")
    intent_table.add_column("Reason")
    if state.order_intent is None:
        intent_table.add_row("-", "-", "-", "-", "No actionable order intent")
    else:
        intent_table.add_row(
            state.order_intent.side,
            str(state.order_intent.quantity),
            f"{state.order_intent.reference_price:.4f}",
            state.order_intent.idempotency_key,
            state.order_intent.reason,
        )

    reconciliation_table = Table(title="Broker Reconciliation", expand=True)
    reconciliation_table.add_column("Status")
    reconciliation_table.add_column("Generated At")
    reconciliation_table.add_column("Pending", justify="right")
    reconciliation_table.add_column("Matched", justify="right")
    reconciliation_table.add_column("Missing", justify="right")
    reconciliation_table.add_column("Stale", justify="right")
    reconciliation_table.add_column("Orphan", justify="right")
    reconciliation_table.add_column("Reason")
    if state.reconciliation is None:
        reconciliation_table.add_row("NOT_RUN", "-", "0", "0", "0", "0", "0", "No reconciliation event yet")
    else:
        reconciliation_table.add_row(
            state.reconciliation.status,
            state.reconciliation.generated_at_utc or "-",
            str(state.reconciliation.pending_count),
            str(state.reconciliation.matched_count),
            str(state.reconciliation.missing_count),
            str(state.reconciliation.stale_missing_count),
            str(state.reconciliation.orphan_broker_count),
            state.reconciliation.reason or "-",
        )

    events_table = Table(title="Recent Events", expand=True)
    events_table.add_column("Time")
    events_table.add_column("Event")
    events_table.add_column("Payload")
    for event in state.recent_events:
        events_table.add_row(event.ts, event.name, event.payload)

    header = Text.assemble(_mode_banner(state.mode), "  ", state.generated_at_utc)
    active_console.print(Panel(header, title="Tradey Dashboard", expand=True))
    active_console.print(quote_table)
    active_console.print(account_table)
    active_console.print(positions_table)
    active_console.print(_signal_table(state))
    active_console.print(risk_table)
    active_console.print(intent_table)
    active_console.print(reconciliation_table)
    active_console.print(events_table)


def render_dashboard(
    quote: QuoteSnapshot,
    mode: str,
    pipeline_output: PipelineOutput,
    recent_events: Iterable[dict],
    account_snapshot: AccountSnapshot | None = None,
    positions: Iterable[PositionSnapshot] | None = None,
    order_intent: OrderIntent | None = None,
    console: Console | None = None,
) -> None:
    state = build_operator_dashboard_state(
        mode=mode,
        quote=quote,
        pipeline_output=pipeline_output,
        recent_events=recent_events,
        account_snapshot=account_snapshot,
        positions=positions,
        order_intent=order_intent,
    )
    render_operator_dashboard(state, console=console)


def main() -> int:
    parser = argparse.ArgumentParser(description="Render a one-shot Tradey dashboard from a sample snapshot")
    parser.parse_args()

    sample_quote = QuoteSnapshot(
        symbol="MY.1155",
        last_price=10.0,
        open_price=9.8,
        high_price=10.2,
        low_price=9.7,
        prev_close_price=9.9,
    )
    sample_pipeline = PipelineOutput(
        signals=[],
        risk_approved=False,
        risk_reasoning="No pipeline data provided",
        final_action="BLOCKED",
    )
    render_dashboard(sample_quote, "SIMULATE", sample_pipeline, [to_log_dict(sample_quote)])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
