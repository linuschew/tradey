from types import SimpleNamespace

from tradey import app as app_module
from tradey.execution.ledger_replay import LedgerReplayReport


def test_main_validate_ledger_returns_failure_for_orphan_duplicates(monkeypatch) -> None:
    monkeypatch.setattr(
        app_module,
        "_parse_args",
        lambda: SimpleNamespace(validate_ledger=True),
    )
    monkeypatch.setattr(
        app_module,
        "validate_order_intent_ledger",
        lambda _path: LedgerReplayReport(
            created_count=1,
            duplicate_ignored_count=1,
            acknowledgement_count=1,
            unique_keys=1,
            orphan_duplicate_count=1,
            orphan_duplicate_keys=("orphan-key",),
            unacknowledged_created_count=0,
            unacknowledged_created_keys=(),
            pending_broker_reconciliation_count=0,
            pending_broker_reconciliation_keys=(),
            stale_reconciliation_count=0,
            stale_reconciliation_keys=(),
        ),
    )

    exit_code = app_module.main()

    assert exit_code == app_module.EXIT_LEDGER_VALIDATION_FAILED


def test_main_validate_ledger_returns_success_when_consistent(monkeypatch) -> None:
    monkeypatch.setattr(
        app_module,
        "_parse_args",
        lambda: SimpleNamespace(validate_ledger=True),
    )
    monkeypatch.setattr(
        app_module,
        "validate_order_intent_ledger",
        lambda _path: LedgerReplayReport(
            created_count=2,
            duplicate_ignored_count=1,
            acknowledgement_count=2,
            unique_keys=2,
            orphan_duplicate_count=0,
            orphan_duplicate_keys=(),
            unacknowledged_created_count=0,
            unacknowledged_created_keys=(),
            pending_broker_reconciliation_count=0,
            pending_broker_reconciliation_keys=(),
            stale_reconciliation_count=0,
            stale_reconciliation_keys=(),
        ),
    )

    exit_code = app_module.main()

    assert exit_code == app_module.EXIT_SUCCESS


def test_main_validate_ledger_returns_failure_for_unacknowledged_created(monkeypatch) -> None:
    monkeypatch.setattr(
        app_module,
        "_parse_args",
        lambda: SimpleNamespace(validate_ledger=True),
    )
    monkeypatch.setattr(
        app_module,
        "validate_order_intent_ledger",
        lambda _path: LedgerReplayReport(
            created_count=2,
            duplicate_ignored_count=0,
            acknowledgement_count=1,
            unique_keys=2,
            orphan_duplicate_count=0,
            orphan_duplicate_keys=(),
            unacknowledged_created_count=1,
            unacknowledged_created_keys=("missing-ack",),
            pending_broker_reconciliation_count=1,
            pending_broker_reconciliation_keys=("missing-ack",),
            stale_reconciliation_count=0,
            stale_reconciliation_keys=(),
        ),
    )

    exit_code = app_module.main()

    assert exit_code == app_module.EXIT_LEDGER_VALIDATION_FAILED


def test_main_validate_ledger_returns_failure_for_stale_reconciliation(monkeypatch) -> None:
    monkeypatch.setattr(
        app_module,
        "_parse_args",
        lambda: SimpleNamespace(validate_ledger=True),
    )
    monkeypatch.setattr(
        app_module,
        "validate_order_intent_ledger",
        lambda _path: LedgerReplayReport(
            created_count=1,
            duplicate_ignored_count=0,
            acknowledgement_count=1,
            unique_keys=1,
            orphan_duplicate_count=0,
            orphan_duplicate_keys=(),
            unacknowledged_created_count=0,
            unacknowledged_created_keys=(),
            pending_broker_reconciliation_count=1,
            pending_broker_reconciliation_keys=("stale-key",),
            stale_reconciliation_count=1,
            stale_reconciliation_keys=("stale-key",),
        ),
    )

    exit_code = app_module.main()

    assert exit_code == app_module.EXIT_LEDGER_VALIDATION_FAILED
