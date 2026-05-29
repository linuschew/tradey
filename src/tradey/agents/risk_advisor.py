from __future__ import annotations

from typing import Any

from tradey.agents.schemas import AgentSignal, MarketContext
from tradey.models import TradingConfig


def risk_assessment(state: dict[str, Any]) -> dict[str, Any]:
    context = MarketContext.model_validate(state["context"])
    config = TradingConfig(**state["trading_config"])
    signals = [AgentSignal.model_validate(item) for item in state.get("signals", [])]

    implied_lot_value = context.last_price * float(config.lot_size)
    if implied_lot_value > config.max_position_value_rm:
        decision = {
            "risk_approved": False,
            "risk_reasoning": "Single lot value exceeds configured position limit.",
            "final_action": "BLOCKED",
        }
    elif not signals:
        decision = {
            "risk_approved": False,
            "risk_reasoning": "No advisory signal produced by the pipeline.",
            "final_action": "BLOCKED",
        }
    else:
        top_signal = max(signals, key=lambda signal: signal.confidence)
        decision = {
            "risk_approved": True,
            "risk_reasoning": "Risk constraints satisfied for advisory-only workflow.",
            "final_action": top_signal.direction,
        }

    next_state = dict(state)
    next_state.update(decision)
    return next_state
