from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any, Iterable


@dataclass(frozen=True)
class PendingBrokerIntent:
    idempotency_key: str
    acknowledged_at_utc: str


@dataclass(frozen=True)
class BrokerReconciliationReport:
    mode: str
    generated_at_utc: str
    grace_seconds: float
    pending_count: int
    broker_key_count: int
    matched_count: int
    missing_count: int
    stale_missing_count: int
    orphan_broker_count: int
    pending_keys: tuple[str, ...]
    broker_keys: tuple[str, ...]
    matched_keys: tuple[str, ...]
    missing_keys: tuple[str, ...]
    stale_missing_keys: tuple[str, ...]
    orphan_broker_keys: tuple[str, ...]


def _extract_key(event: dict[str, Any]) -> str | None:
    payload = event.get("payload")
    if not isinstance(payload, dict):
        return None
    key = payload.get("idempotency_key")
    if not isinstance(key, str):
        return None
    normalized = key.strip()
    if not normalized:
        return None
    return normalized


def _extract_key_list(raw: Any) -> tuple[str, ...]:
    if not isinstance(raw, (list, tuple, set)):
        return ()

    values: list[str] = []
    for item in raw:
        if not isinstance(item, str):
            continue
        normalized = item.strip()
        if not normalized:
            continue
        values.append(normalized)
    return tuple(values)


def _parse_utc(value: str) -> datetime | None:
    if not value:
        return None

    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"

    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None

    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def load_pending_broker_intents(events: Iterable[dict]) -> tuple[PendingBrokerIntent, ...]:
    pending_by_key: dict[str, PendingBrokerIntent] = {}

    for event in events:
        if not isinstance(event, dict):
            continue

        event_name = event.get("event")
        payload = event.get("payload")
        if not isinstance(payload, dict):
            continue

        if event_name == "execution_acknowledgement":
            key = _extract_key(event)
            if key is None:
                continue

            if payload.get("state") != "LIVE_AUTO_APPROVED_PENDING_BROKER":
                continue

            acknowledged_at_utc = payload.get("acknowledged_at_utc")
            if not isinstance(acknowledged_at_utc, str):
                acknowledged_at_utc = ""
            pending_by_key[key] = PendingBrokerIntent(
                idempotency_key=key,
                acknowledged_at_utc=acknowledged_at_utc,
            )
            continue

        if event_name == "broker_reconciliation":
            for matched_key in _extract_key_list(payload.get("matched_keys")):
                pending_by_key.pop(matched_key, None)

    return tuple(sorted(pending_by_key.values(), key=lambda item: item.idempotency_key))


def include_pending_intent(
    pending_intents: Iterable[PendingBrokerIntent],
    *,
    idempotency_key: str,
    acknowledged_at_utc: str,
) -> tuple[PendingBrokerIntent, ...]:
    pending_by_key = {intent.idempotency_key: intent for intent in pending_intents}
    normalized = idempotency_key.strip()
    if normalized:
        pending_by_key[normalized] = PendingBrokerIntent(
            idempotency_key=normalized,
            acknowledged_at_utc=acknowledged_at_utc,
        )
    return tuple(sorted(pending_by_key.values(), key=lambda item: item.idempotency_key))


def reconcile_pending_broker_intents(
    pending_intents: Iterable[PendingBrokerIntent],
    broker_idempotency_keys: Iterable[str],
    *,
    mode: str,
    grace_seconds: float,
    now_utc: str | None = None,
) -> BrokerReconciliationReport:
    normalized_broker_keys = {
        key.strip()
        for key in broker_idempotency_keys
        if isinstance(key, str) and key.strip()
    }

    normalized_pending = tuple(
        PendingBrokerIntent(
            idempotency_key=intent.idempotency_key.strip(),
            acknowledged_at_utc=intent.acknowledged_at_utc,
        )
        for intent in pending_intents
        if isinstance(intent.idempotency_key, str) and intent.idempotency_key.strip()
    )

    pending_by_key = {
        intent.idempotency_key: intent
        for intent in normalized_pending
    }
    pending_keys = set(pending_by_key)
    matched_keys = pending_keys & normalized_broker_keys
    missing_keys = pending_keys - normalized_broker_keys
    orphan_broker_keys = normalized_broker_keys - pending_keys

    generated_at = now_utc or datetime.now(timezone.utc).isoformat()
    now_dt = _parse_utc(generated_at) or datetime.now(timezone.utc)

    stale_missing_keys: set[str] = set()
    for key in missing_keys:
        acknowledged_dt = _parse_utc(pending_by_key[key].acknowledged_at_utc)
        if acknowledged_dt is None:
            stale_missing_keys.add(key)
            continue
        age_seconds = (now_dt - acknowledged_dt).total_seconds()
        if age_seconds >= max(0.0, grace_seconds):
            stale_missing_keys.add(key)

    return BrokerReconciliationReport(
        mode=mode,
        generated_at_utc=generated_at,
        grace_seconds=max(0.0, grace_seconds),
        pending_count=len(pending_keys),
        broker_key_count=len(normalized_broker_keys),
        matched_count=len(matched_keys),
        missing_count=len(missing_keys),
        stale_missing_count=len(stale_missing_keys),
        orphan_broker_count=len(orphan_broker_keys),
        pending_keys=tuple(sorted(pending_keys)),
        broker_keys=tuple(sorted(normalized_broker_keys)),
        matched_keys=tuple(sorted(matched_keys)),
        missing_keys=tuple(sorted(missing_keys)),
        stale_missing_keys=tuple(sorted(stale_missing_keys)),
        orphan_broker_keys=tuple(sorted(orphan_broker_keys)),
    )


def to_log_dict(report: BrokerReconciliationReport) -> dict[str, Any]:
    return asdict(report)
