import json

from tradey.execution.ledger_replay import (
    load_events_from_jsonl,
    replay_order_intent_events,
    validate_order_intent_ledger,
)


def test_replay_detects_orphan_duplicate_keys() -> None:
    events = [
        {
            "event": "order_intent_created",
            "payload": {"idempotency_key": "k1", "event_version": 2},
        },
        {"event": "execution_acknowledgement", "payload": {"idempotency_key": "k1"}},
        {"event": "order_intent_duplicate_ignored", "payload": {"idempotency_key": "k1"}},
        {"event": "order_intent_duplicate_ignored", "payload": {"idempotency_key": "k2"}},
    ]

    report = replay_order_intent_events(events)

    assert report.created_count == 1
    assert report.duplicate_ignored_count == 2
    assert report.acknowledgement_count == 1
    assert report.unique_keys == 1
    assert report.orphan_duplicate_count == 1
    assert report.orphan_duplicate_keys == ("k2",)
    assert report.unacknowledged_created_count == 0
    assert report.unacknowledged_created_keys == ()
    assert report.pending_broker_reconciliation_count == 0
    assert report.pending_broker_reconciliation_keys == ()
    assert report.stale_reconciliation_count == 0
    assert report.stale_reconciliation_keys == ()


def test_replay_detects_unacknowledged_created_keys() -> None:
    events = [
        {
            "event": "order_intent_created",
            "payload": {"idempotency_key": "k1", "event_version": 2},
        },
        {
            "event": "order_intent_created",
            "payload": {"idempotency_key": "k2", "event_version": 2},
        },
        {"event": "execution_acknowledgement", "payload": {"idempotency_key": "k1"}},
    ]

    report = replay_order_intent_events(events)

    assert report.created_count == 2
    assert report.acknowledgement_count == 1
    assert report.unacknowledged_created_count == 1
    assert report.unacknowledged_created_keys == ("k2",)
    assert report.pending_broker_reconciliation_count == 0
    assert report.pending_broker_reconciliation_keys == ()
    assert report.stale_reconciliation_count == 0
    assert report.stale_reconciliation_keys == ()


def test_replay_legacy_created_events_do_not_require_acknowledgement() -> None:
    events = [
        {"event": "order_intent_created", "payload": {"idempotency_key": "legacy-key"}},
    ]

    report = replay_order_intent_events(events)

    assert report.created_count == 1
    assert report.acknowledgement_count == 0
    assert report.unacknowledged_created_count == 0
    assert report.unacknowledged_created_keys == ()
    assert report.pending_broker_reconciliation_count == 0
    assert report.pending_broker_reconciliation_keys == ()
    assert report.stale_reconciliation_count == 0
    assert report.stale_reconciliation_keys == ()


def test_replay_detects_stale_broker_reconciliation_keys() -> None:
    events = [
        {
            "event": "order_intent_created",
            "payload": {"idempotency_key": "k1", "event_version": 2},
        },
        {
            "event": "execution_acknowledgement",
            "payload": {
                "idempotency_key": "k1",
                "state": "LIVE_AUTO_APPROVED_PENDING_BROKER",
            },
        },
        {
            "event": "broker_reconciliation",
            "payload": {
                "missing_keys": ["k1"],
                "stale_missing_keys": ["k1"],
                "matched_keys": [],
            },
        },
    ]

    report = replay_order_intent_events(events)

    assert report.pending_broker_reconciliation_count == 1
    assert report.pending_broker_reconciliation_keys == ("k1",)
    assert report.stale_reconciliation_count == 1
    assert report.stale_reconciliation_keys == ("k1",)


def test_replay_clears_stale_reconciliation_when_later_matched() -> None:
    events = [
        {
            "event": "order_intent_created",
            "payload": {"idempotency_key": "k1", "event_version": 2},
        },
        {
            "event": "execution_acknowledgement",
            "payload": {
                "idempotency_key": "k1",
                "state": "LIVE_AUTO_APPROVED_PENDING_BROKER",
            },
        },
        {
            "event": "broker_reconciliation",
            "payload": {
                "missing_keys": ["k1"],
                "stale_missing_keys": ["k1"],
                "matched_keys": [],
            },
        },
        {
            "event": "broker_reconciliation",
            "payload": {
                "missing_keys": [],
                "stale_missing_keys": [],
                "matched_keys": ["k1"],
            },
        },
    ]

    report = replay_order_intent_events(events)

    assert report.pending_broker_reconciliation_count == 0
    assert report.pending_broker_reconciliation_keys == ()
    assert report.stale_reconciliation_count == 0
    assert report.stale_reconciliation_keys == ()


def test_load_events_from_jsonl_skips_malformed_lines(tmp_path) -> None:
    ledger_path = tmp_path / "event_ledger.jsonl"
    with ledger_path.open("w", encoding="utf-8") as handle:
        handle.write(json.dumps({"event": "order_intent_created", "payload": {"idempotency_key": "k1"}}) + "\n")
        handle.write("not-json\n")
        handle.write("\n")
        handle.write(json.dumps({"event": "risk_decision", "payload": {"allowed": True}}) + "\n")

    events = load_events_from_jsonl(ledger_path)

    assert len(events) == 2
    assert events[0]["event"] == "order_intent_created"
    assert events[1]["event"] == "risk_decision"


def test_validate_order_intent_ledger_from_file(tmp_path) -> None:
    ledger_path = tmp_path / "event_ledger.jsonl"
    with ledger_path.open("w", encoding="utf-8") as handle:
        handle.write(
            json.dumps(
                {
                    "event": "order_intent_created",
                    "payload": {"idempotency_key": "k1", "event_version": 2},
                }
            )
            + "\n"
        )
        handle.write(
            json.dumps({"event": "execution_acknowledgement", "payload": {"idempotency_key": "k1"}})
            + "\n"
        )
        handle.write(json.dumps({"event": "order_intent_duplicate_ignored", "payload": {"idempotency_key": "k1"}}) + "\n")

    report = validate_order_intent_ledger(ledger_path)

    assert report.created_count == 1
    assert report.duplicate_ignored_count == 1
    assert report.acknowledgement_count == 1
    assert report.orphan_duplicate_count == 0
    assert report.unacknowledged_created_count == 0
    assert report.pending_broker_reconciliation_count == 0
    assert report.pending_broker_reconciliation_keys == ()
    assert report.stale_reconciliation_count == 0
    assert report.stale_reconciliation_keys == ()
