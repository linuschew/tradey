from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from typing import Any, Iterable

from tradey.agents.schemas import PipelineOutput
from tradey.models import AccountSnapshot, OrderIntent, PositionSnapshot, QuoteSnapshot


_MAX_RECENT_EVENTS = 5
_SENSITIVE_PAYLOAD_KEYS = (
    "password",
    "secret",
    "token",
    "api_key",
    "apikey",
)


@dataclass(frozen=True)
class OperatorSignalView:
    agent_name: str
    action: str
    confidence: float
    reasoning: str


@dataclass(frozen=True)
class OperatorRiskView:
    approved: bool
    final_action: str
    reason: str


@dataclass(frozen=True)
class OperatorEventView:
    ts: str
    name: str
    payload: str


@dataclass(frozen=True)
class OperatorAccountView:
    account_id: str
    currency: str
    total_assets: float | None
    cash: float | None
    market_value: float | None


@dataclass(frozen=True)
class OperatorPositionView:
    symbol: str
    quantity: float
    market_value: float | None
    unrealized_pl: float | None


@dataclass(frozen=True)
class OperatorOrderIntentView:
    side: str
    quantity: int
    reference_price: float
    idempotency_key: str
    reason: str


@dataclass(frozen=True)
class OperatorReconciliationView:
    status: str
    generated_at_utc: str
    pending_count: int
    matched_count: int
    missing_count: int
    stale_missing_count: int
    orphan_broker_count: int
    reason: str | None


@dataclass(frozen=True)
class OperatorDashboardState:
    mode: str
    generated_at_utc: str
    quote: QuoteSnapshot
    signals: tuple[OperatorSignalView, ...]
    risk: OperatorRiskView
    recent_events: tuple[OperatorEventView, ...]
    account: OperatorAccountView | None
    positions: tuple[OperatorPositionView, ...]
    order_intent: OperatorOrderIntentView | None
    reconciliation: OperatorReconciliationView | None


def _to_event_views(recent_events: Iterable[dict]) -> tuple[OperatorEventView, ...]:
    items = list(recent_events)
    event_views: list[OperatorEventView] = []
    for event in items[-_MAX_RECENT_EVENTS:]:
        if not isinstance(event, dict):
            event_views.append(OperatorEventView(ts="", name="", payload="{}"))
            continue

        event_views.append(
            OperatorEventView(
                ts=str(event.get("ts") or ""),
                name=str(event.get("event") or ""),
                payload=_serialize_payload(event.get("payload", {})),
            )
        )

    return tuple(event_views)


def _serialize_payload(payload: Any) -> str:
    safe_payload = _sanitize_payload(payload if payload is not None else {})
    try:
        return json.dumps(safe_payload, sort_keys=True)
    except (TypeError, ValueError):
        return json.dumps(
            {"error": "payload_serialization_failed", "type": type(safe_payload).__name__},
            sort_keys=True,
        )


def _sanitize_payload(payload: Any) -> Any:
    if isinstance(payload, dict):
        sanitized: dict[str, Any] = {}
        for key, value in payload.items():
            key_str = str(key)
            if any(sensitive in key_str.lower() for sensitive in _SENSITIVE_PAYLOAD_KEYS):
                sanitized[key_str] = "<redacted>"
            else:
                sanitized[key_str] = _sanitize_payload(value)
        return sanitized

    if isinstance(payload, (list, tuple, set)):
        return [_sanitize_payload(item) for item in payload]

    if payload is None or isinstance(payload, (str, int, float, bool)):
        return payload

    return f"<unserializable:{type(payload).__name__}>"


def _to_non_negative_int(value: Any) -> int:
    if isinstance(value, bool):
        return 0
    if isinstance(value, int):
        return max(0, value)
    if isinstance(value, float):
        return max(0, int(value))
    return 0


def _count_from_payload(payload: dict[str, Any], count_key: str, keys_key: str) -> int:
    """Extract non-negative count from payload.

    Explicit numeric count takes precedence. If absent, falls back to key-list length.
    """
    raw_count = payload.get(count_key)
    if isinstance(raw_count, (int, float)) and not isinstance(raw_count, bool):
        return _to_non_negative_int(raw_count)

    raw_keys = payload.get(keys_key)
    if isinstance(raw_keys, (list, tuple, set)):
        return len(
            [
                item
                for item in raw_keys
                if isinstance(item, str) and item.strip()
            ]
        )
    return 0


def _to_reconciliation_view(recent_events: Iterable[dict]) -> OperatorReconciliationView | None:
    for event in reversed(list(recent_events)):
        if not isinstance(event, dict):
            continue

        event_name = event.get("event")
        payload = event.get("payload")
        if not isinstance(payload, dict):
            payload = {}

        if event_name == "broker_reconciliation_error":
            return OperatorReconciliationView(
                status="ERROR",
                generated_at_utc=str(event.get("ts") or ""),
                pending_count=_count_from_payload(payload, "pending_count", "pending_keys"),
                matched_count=0,
                missing_count=0,
                stale_missing_count=0,
                orphan_broker_count=0,
                reason=str(payload.get("reason") or "unknown"),
            )

        if event_name == "broker_reconciliation":
            pending_count = _count_from_payload(payload, "pending_count", "pending_keys")
            matched_count = _count_from_payload(payload, "matched_count", "matched_keys")
            missing_count = _count_from_payload(payload, "missing_count", "missing_keys")
            stale_missing_count = _count_from_payload(
                payload,
                "stale_missing_count",
                "stale_missing_keys",
            )
            orphan_broker_count = _count_from_payload(
                payload,
                "orphan_broker_count",
                "orphan_broker_keys",
            )

            if stale_missing_count > 0:
                status = "STALE_MISMATCH"
            elif missing_count > 0:
                status = "PENDING_MATCH"
            else:
                status = "HEALTHY"

            return OperatorReconciliationView(
                status=status,
                generated_at_utc=str(payload.get("generated_at_utc") or event.get("ts") or ""),
                pending_count=pending_count,
                matched_count=matched_count,
                missing_count=missing_count,
                stale_missing_count=stale_missing_count,
                orphan_broker_count=orphan_broker_count,
                reason=None,
            )

    return None


def _to_account_view(account_snapshot: AccountSnapshot | None) -> OperatorAccountView | None:
    if account_snapshot is None:
        return None
    return OperatorAccountView(
        account_id=account_snapshot.account_id,
        currency=account_snapshot.currency,
        total_assets=account_snapshot.total_assets,
        cash=account_snapshot.cash,
        market_value=account_snapshot.market_value,
    )


def _to_position_views(positions: Iterable[PositionSnapshot] | None) -> tuple[OperatorPositionView, ...]:
    return tuple(
        OperatorPositionView(
            symbol=position.symbol,
            quantity=position.quantity,
            market_value=position.market_value,
            unrealized_pl=position.unrealized_pl,
        )
        for position in (positions or [])
    )


def _to_order_intent_view(order_intent: OrderIntent | None) -> OperatorOrderIntentView | None:
    if order_intent is None:
        return None
    return OperatorOrderIntentView(
        side=order_intent.side,
        quantity=order_intent.quantity,
        reference_price=order_intent.reference_price,
        idempotency_key=order_intent.idempotency_key,
        reason=order_intent.risk_reasoning,
    )


def build_operator_dashboard_state(
    *,
    mode: str,
    quote: QuoteSnapshot,
    pipeline_output: PipelineOutput,
    recent_events: Iterable[dict],
    account_snapshot: AccountSnapshot | None = None,
    positions: Iterable[PositionSnapshot] | None = None,
    order_intent: OrderIntent | None = None,
) -> OperatorDashboardState:
    if mode not in {"SIMULATE", "REAL"}:
        raise ValueError(f"Invalid mode: {mode}. Must be 'SIMULATE' or 'REAL'")

    recent_event_items = list(recent_events)

    return OperatorDashboardState(
        mode=mode,
        generated_at_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        quote=quote,
        signals=tuple(
            OperatorSignalView(
                agent_name=signal.agent_name,
                action=signal.direction,
                confidence=signal.confidence,
                reasoning=signal.reasoning,
            )
            for signal in pipeline_output.signals
        ),
        risk=OperatorRiskView(
            approved=pipeline_output.risk_approved,
            final_action=pipeline_output.final_action,
            reason=pipeline_output.risk_reasoning,
        ),
        recent_events=_to_event_views(recent_event_items),
        account=_to_account_view(account_snapshot),
        positions=_to_position_views(positions),
        order_intent=_to_order_intent_view(order_intent),
        reconciliation=_to_reconciliation_view(recent_event_items),
    )
