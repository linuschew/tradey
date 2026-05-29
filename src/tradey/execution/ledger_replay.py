from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class LedgerReplayReport:
    created_count: int
    duplicate_ignored_count: int
    acknowledgement_count: int
    unique_keys: int
    orphan_duplicate_count: int
    orphan_duplicate_keys: tuple[str, ...]
    unacknowledged_created_count: int
    unacknowledged_created_keys: tuple[str, ...]
    pending_broker_reconciliation_count: int
    pending_broker_reconciliation_keys: tuple[str, ...]
    stale_reconciliation_count: int
    stale_reconciliation_keys: tuple[str, ...]


def _extract_key(event: dict) -> str | None:
    payload = event.get("payload")
    if not isinstance(payload, dict):
        return None
    key = payload.get("idempotency_key")
    if not isinstance(key, str) or not key:
        return None
    return key


def _extract_key_list(raw: object) -> tuple[str, ...]:
    if not isinstance(raw, (list, tuple, set)):
        return ()

    keys: list[str] = []
    for item in raw:
        if not isinstance(item, str):
            continue
        normalized = item.strip()
        if not normalized:
            continue
        keys.append(normalized)
    return tuple(keys)


def replay_order_intent_events(events: Iterable[dict]) -> LedgerReplayReport:
    created_keys: set[str] = set()
    ack_required_created_keys: set[str] = set()
    acknowledged_keys: set[str] = set()
    pending_broker_ack_keys: set[str] = set()
    matched_reconciliation_keys: set[str] = set()
    reconciliation_status_by_key: dict[str, str] = {}
    orphan_duplicates: list[str] = []
    created_count = 0
    duplicate_ignored_count = 0
    acknowledgement_count = 0

    for event in events:
        if not isinstance(event, dict):
            continue
        event_name = event.get("event")
        payload = event.get("payload")
        if not isinstance(payload, dict):
            payload = {}

        if event_name == "broker_reconciliation":
            for key in _extract_key_list(payload.get("missing_keys")):
                reconciliation_status_by_key[key] = "missing"
            for key in _extract_key_list(payload.get("stale_missing_keys")):
                reconciliation_status_by_key[key] = "stale"
            for key in _extract_key_list(payload.get("matched_keys")):
                reconciliation_status_by_key[key] = "matched"
                matched_reconciliation_keys.add(key)
            continue

        if event_name not in {
            "order_intent_created",
            "order_intent_duplicate_ignored",
            "execution_acknowledgement",
        }:
            continue

        key = _extract_key(event)
        if key is None:
            continue

        if event_name == "order_intent_created":
            created_count += 1
            created_keys.add(key)
            if payload.get("event_version") == 2:
                ack_required_created_keys.add(key)
            continue

        if event_name == "execution_acknowledgement":
            acknowledgement_count += 1
            acknowledged_keys.add(key)
            if payload.get("state") == "LIVE_AUTO_APPROVED_PENDING_BROKER":
                pending_broker_ack_keys.add(key)
            continue

        duplicate_ignored_count += 1
        if key not in created_keys:
            orphan_duplicates.append(key)

    unacknowledged_created_keys = tuple(sorted(ack_required_created_keys - acknowledged_keys))
    pending_broker_reconciliation_keys = tuple(
        sorted(pending_broker_ack_keys - matched_reconciliation_keys)
    )
    stale_reconciliation_keys = tuple(
        sorted(
            key
            for key, status in reconciliation_status_by_key.items()
            if status == "stale"
            and key in pending_broker_ack_keys
            and key not in matched_reconciliation_keys
        )
    )

    return LedgerReplayReport(
        created_count=created_count,
        duplicate_ignored_count=duplicate_ignored_count,
        acknowledgement_count=acknowledgement_count,
        unique_keys=len(created_keys),
        orphan_duplicate_count=len(orphan_duplicates),
        orphan_duplicate_keys=tuple(orphan_duplicates),
        unacknowledged_created_count=len(unacknowledged_created_keys),
        unacknowledged_created_keys=unacknowledged_created_keys,
        pending_broker_reconciliation_count=len(pending_broker_reconciliation_keys),
        pending_broker_reconciliation_keys=pending_broker_reconciliation_keys,
        stale_reconciliation_count=len(stale_reconciliation_keys),
        stale_reconciliation_keys=stale_reconciliation_keys,
    )


def load_events_from_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []

    events: list[dict] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                parsed = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, dict):
                events.append(parsed)
    return events


def validate_order_intent_ledger(path: Path) -> LedgerReplayReport:
    return replay_order_intent_events(load_events_from_jsonl(path))
