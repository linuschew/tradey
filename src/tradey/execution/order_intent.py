from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json

from tradey.agents.schemas import PipelineOutput
from tradey.models import OrderIntent, QuoteSnapshot, TradingConfig


def _signal_summary(pipeline_output: PipelineOutput) -> str:
    if not pipeline_output.signals:
        return "none"

    top_signals = pipeline_output.signals[:3]
    return "; ".join(
        f"{signal.agent_name}:{signal.direction}:{signal.confidence:.2f}"
        for signal in top_signals
    )


def make_idempotency_key(
    *,
    mode: str,
    symbol: str,
    side: str,
    quantity: int,
    reference_price: float,
    risk_reasoning: str,
    signal_summary: str,
) -> str:
    canonical_payload = {
        "mode": mode,
        "symbol": symbol,
        "side": side,
        "quantity": quantity,
        "reference_price": round(reference_price, 4),
        "risk_reasoning": risk_reasoning,
        "signal_summary": signal_summary,
    }
    encoded = json.dumps(canonical_payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()[:24]


def build_order_intent(
    snapshot: QuoteSnapshot,
    pipeline_output: PipelineOutput,
    trading: TradingConfig,
    mode: str,
    created_at_utc: str | None = None,
) -> OrderIntent | None:
    if not pipeline_output.risk_approved:
        return None
    if pipeline_output.final_action not in {"BUY", "SELL"}:
        return None

    signal_summary = _signal_summary(pipeline_output)
    idempotency_key = make_idempotency_key(
        mode=mode,
        symbol=snapshot.symbol,
        side=pipeline_output.final_action,
        quantity=trading.lot_size,
        reference_price=snapshot.last_price,
        risk_reasoning=pipeline_output.risk_reasoning,
        signal_summary=signal_summary,
    )

    return OrderIntent(
        idempotency_key=idempotency_key,
        created_at_utc=created_at_utc or datetime.now(timezone.utc).isoformat(),
        mode=mode,
        symbol=snapshot.symbol,
        side=pipeline_output.final_action,
        quantity=trading.lot_size,
        reference_price=snapshot.last_price,
        risk_reasoning=pipeline_output.risk_reasoning,
        signal_summary=signal_summary,
    )


def to_log_dict(order_intent: OrderIntent) -> dict:
    return asdict(order_intent)
