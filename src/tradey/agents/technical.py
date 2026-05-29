from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from tradey.agents.schemas import AgentSignal, MarketContext


BASE_CONFIDENCE = 0.55
MOMENTUM_BASE_CONFIDENCE = 0.6
MAX_CONFIDENCE = 0.9
MAX_MOMENTUM_WINDOW = 0.04
CONFIDENCE_SCALE = 5.0


def technical_analysis(state: dict[str, Any]) -> dict[str, Any]:
    context = MarketContext.model_validate(state["context"])

    delta = context.last_price - context.prev_close_price
    change_pct = 0.0
    if context.prev_close_price > 0:
        change_pct = delta / context.prev_close_price

    day_range = max(context.high_price - context.low_price, 1e-9)
    range_position = (context.last_price - context.low_price) / day_range
    range_position = max(0.0, min(1.0, range_position))

    direction = "HOLD"
    confidence = BASE_CONFIDENCE
    reasoning = "Price action is mixed."

    if change_pct >= 0.01 and range_position >= 0.6:
        direction = "BUY"
        confidence = min(
            MAX_CONFIDENCE,
            MOMENTUM_BASE_CONFIDENCE + min(change_pct, MAX_MOMENTUM_WINDOW) * CONFIDENCE_SCALE,
        )
        reasoning = (
            "Bullish intraday momentum: price is above previous close and sits in upper range."
        )
    elif change_pct <= -0.01 and range_position <= 0.4:
        direction = "SELL"
        confidence = min(
            MAX_CONFIDENCE,
            MOMENTUM_BASE_CONFIDENCE + min(abs(change_pct), MAX_MOMENTUM_WINDOW) * CONFIDENCE_SCALE,
        )
        reasoning = (
            "Bearish intraday momentum: price is below previous close and sits in lower range."
        )

    signal = AgentSignal(
        agent_name="technical",
        direction=direction,
        confidence=round(confidence, 3),
        reasoning=reasoning,
        timestamp=datetime.now(timezone.utc).isoformat(),
    )
    signals = list(state.get("signals", []))
    signals.append(signal)

    next_state = dict(state)
    next_state["signals"] = signals
    return next_state
