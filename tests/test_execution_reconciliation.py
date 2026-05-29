from tradey.execution.reconciliation import (
    PendingBrokerIntent,
    include_pending_intent,
    load_pending_broker_intents,
    reconcile_pending_broker_intents,
)


def test_load_pending_broker_intents_filters_to_live_auto_approved() -> None:
    events = [
        {
            "event": "execution_acknowledgement",
            "payload": {
                "idempotency_key": "k1",
                "state": "LIVE_AUTO_APPROVED_PENDING_BROKER",
                "acknowledged_at_utc": "2026-05-29T00:00:00+00:00",
            },
        },
        {
            "event": "execution_acknowledgement",
            "payload": {
                "idempotency_key": "k2",
                "state": "SIMULATE_ACCEPTED",
                "acknowledged_at_utc": "2026-05-29T00:00:00+00:00",
            },
        },
        {
            "event": "broker_reconciliation",
            "payload": {
                "matched_keys": ["k1"],
                "missing_keys": [],
                "stale_missing_keys": [],
            },
        },
    ]

    pending = load_pending_broker_intents(events)

    assert pending == ()


def test_include_pending_intent_upserts_by_key() -> None:
    pending = (
        PendingBrokerIntent(idempotency_key="k1", acknowledged_at_utc="2026-05-29T00:00:00+00:00"),
    )

    updated = include_pending_intent(
        pending,
        idempotency_key="k1",
        acknowledged_at_utc="2026-05-29T00:01:00+00:00",
    )

    assert len(updated) == 1
    assert updated[0].idempotency_key == "k1"
    assert updated[0].acknowledged_at_utc == "2026-05-29T00:01:00+00:00"


def test_reconcile_pending_broker_intents_classifies_keys() -> None:
    pending = (
        PendingBrokerIntent(idempotency_key="k1", acknowledged_at_utc="2026-05-29T00:00:00+00:00"),
        PendingBrokerIntent(idempotency_key="k2", acknowledged_at_utc="2026-05-29T00:10:00+00:00"),
    )

    report = reconcile_pending_broker_intents(
        pending,
        broker_idempotency_keys={"k1", "k3"},
        mode="REAL",
        grace_seconds=300,
        now_utc="2026-05-29T00:20:00+00:00",
    )

    assert report.mode == "REAL"
    assert report.pending_count == 2
    assert report.broker_key_count == 2
    assert report.matched_count == 1
    assert report.missing_count == 1
    assert report.stale_missing_count == 1
    assert report.orphan_broker_count == 1
    assert report.matched_keys == ("k1",)
    assert report.missing_keys == ("k2",)
    assert report.stale_missing_keys == ("k2",)
    assert report.orphan_broker_keys == ("k3",)
