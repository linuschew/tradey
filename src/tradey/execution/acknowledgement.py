from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any

from tradey.models import ExecutionAcknowledgement, OrderIntent

STATE_SIMULATE_ACCEPTED = "SIMULATE_ACCEPTED"
STATE_LIVE_PENDING_MANUAL_APPROVAL = "LIVE_PENDING_MANUAL_APPROVAL"
STATE_LIVE_AUTO_APPROVED_PENDING_BROKER = "LIVE_AUTO_APPROVED_PENDING_BROKER"


def build_execution_acknowledgement(
    order_intent: OrderIntent | None,
    mode: str,
    manual_approval_required: bool,
) -> ExecutionAcknowledgement | None:
    if order_intent is None:
        return None

    if mode == "SIMULATE":
        state = STATE_SIMULATE_ACCEPTED
        reason = "SIMULATE mode auto-acknowledges advisory order intents"
    elif manual_approval_required:
        state = STATE_LIVE_PENDING_MANUAL_APPROVAL
        reason = "REAL mode requires manual approval before broker execution"
    else:
        state = STATE_LIVE_AUTO_APPROVED_PENDING_BROKER
        reason = "REAL mode manual gate disabled; intent is pending broker reconciliation"

    return ExecutionAcknowledgement(
        idempotency_key=order_intent.idempotency_key,
        state=state,
        mode=mode,
        acknowledged_at_utc=datetime.now(timezone.utc).isoformat(),
        reason=reason,
    )


def to_log_dict(ack: ExecutionAcknowledgement) -> dict[str, Any]:
    return asdict(ack)
