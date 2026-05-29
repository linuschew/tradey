from __future__ import annotations

from dataclasses import asdict
import logging
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from tradey.agents.risk_advisor import risk_assessment
from tradey.agents.schemas import AgentSignal, MarketContext, PipelineOutput
from tradey.agents.technical import technical_analysis
from tradey.models import QuoteSnapshot, TradingConfig


logger = logging.getLogger(__name__)


class PipelineState(TypedDict, total=False):
    context: dict[str, Any]
    trading_config: dict[str, Any]
    signals: list[dict[str, Any]]
    risk_approved: bool
    risk_reasoning: str
    final_action: str


def _run_technical(state: PipelineState) -> PipelineState:
    next_state = technical_analysis(state)
    signals = [signal.model_dump() for signal in next_state.get("signals", [])]
    next_state["signals"] = signals
    return next_state


def _run_risk(state: PipelineState) -> PipelineState:
    return risk_assessment(state)


def _build_graph() -> Any:
    graph = StateGraph(PipelineState)
    graph.add_node("technical_analysis", _run_technical)
    graph.add_node("risk_assessment", _run_risk)
    graph.add_edge(START, "technical_analysis")
    graph.add_edge("technical_analysis", "risk_assessment")
    graph.add_edge("risk_assessment", END)
    return graph.compile()


_PIPELINE = _build_graph()


def run_pipeline(quote: QuoteSnapshot, config: TradingConfig, mode: str) -> PipelineOutput:
    if quote.last_price <= 0 or quote.prev_close_price <= 0:
        return PipelineOutput(
            signals=[],
            risk_approved=False,
            risk_reasoning="Invalid quote data: non-positive price",
            final_action="BLOCKED",
        )

    context = MarketContext(
        symbol=quote.symbol,
        last_price=quote.last_price,
        open_price=quote.open_price,
        high_price=quote.high_price,
        low_price=quote.low_price,
        prev_close_price=quote.prev_close_price,
        mode=mode,
    )

    initial_state: PipelineState = {
        "context": context.model_dump(),
        "trading_config": asdict(config),
        "signals": [],
    }

    try:
        final_state = _PIPELINE.invoke(initial_state)
    except Exception as exc:
        logger.exception("Pipeline execution failed for %s: %s", quote.symbol, exc)
        return PipelineOutput(
            signals=[],
            risk_approved=False,
            risk_reasoning="Pipeline execution failed",
            final_action="BLOCKED",
        )

    parsed_signals = [
        AgentSignal.model_validate(signal) for signal in final_state.get("signals", [])
    ]

    final_action = final_state.get("final_action", "BLOCKED")
    if final_action not in {"BUY", "SELL", "HOLD", "BLOCKED"}:
        final_action = "BLOCKED"

    return PipelineOutput(
        signals=parsed_signals,
        risk_approved=bool(final_state.get("risk_approved", False)),
        risk_reasoning=str(final_state.get("risk_reasoning", "No risk decision")),
        final_action=final_action,
    )
