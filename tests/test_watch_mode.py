from types import SimpleNamespace

from tradey.app import (
    EXIT_QUOTE_CONNECTOR_ERROR,
    EXIT_RISK_GATE_BLOCKED,
    EXIT_SUCCESS,
    EXIT_WATCH_FAILURE_LIMIT,
    _run_watch_mode,
)
from tradey.models import AppConfig, MoomooConfig, TradingConfig


def _config(mode: str) -> AppConfig:
    return AppConfig(
        moomoo=MoomooConfig(
            host="127.0.0.1",
            port=11111,
            trade_env=mode,
            security_firm="FUTU",
            trade_password_plain="secret",
        ),
        trading=TradingConfig(
            watch_symbol="MY.1155",
            max_position_value_rm=20000.0,
            max_daily_loss_rm=500.0,
            require_manual_approval_live=True,
            lot_size=100,
            quote_timeout_seconds=8.0,
        ),
    )


def _args() -> SimpleNamespace:
    return SimpleNamespace(
        interval=1.0,
        max_consecutive_failures=5,
        heartbeat_seconds=15.0,
        demo=True,
    )


def test_watch_mode_recovers_after_transient_connectivity_failure(monkeypatch) -> None:
    config = _config("SIMULATE")
    args = _args()
    events = []
    cycle_results = iter([EXIT_QUOTE_CONNECTOR_ERROR, EXIT_SUCCESS])

    monkeypatch.setattr("tradey.app._run_cycle", lambda *_: next(cycle_results))
    monkeypatch.setattr("tradey.app._append_event", lambda name, payload: events.append((name, payload)))
    monkeypatch.setattr("tradey.app.time.sleep", lambda _: None)

    exit_code = _run_watch_mode(config, args, console=None, max_cycles=1)

    assert exit_code == EXIT_SUCCESS
    assert any(event[0] == "connectivity_reconnecting" for event in events)
    assert any(event[0] == "connectivity_restored" for event in events)


def test_watch_mode_real_mode_stops_after_first_connectivity_failure(monkeypatch) -> None:
    config = _config("REAL")
    args = _args()
    events = []

    monkeypatch.setattr("tradey.app._run_cycle", lambda *_: EXIT_QUOTE_CONNECTOR_ERROR)
    monkeypatch.setattr("tradey.app._append_event", lambda name, payload: events.append((name, payload)))
    monkeypatch.setattr("tradey.app.time.sleep", lambda _: None)

    exit_code = _run_watch_mode(config, args, console=None)

    assert exit_code == EXIT_WATCH_FAILURE_LIMIT
    assert any(event[0] == "connectivity_lost" for event in events)


def test_watch_mode_exits_immediately_on_non_retryable_failure(monkeypatch) -> None:
    config = _config("SIMULATE")
    args = _args()

    monkeypatch.setattr("tradey.app._run_cycle", lambda *_: EXIT_RISK_GATE_BLOCKED)
    monkeypatch.setattr("tradey.app.time.sleep", lambda _: None)

    exit_code = _run_watch_mode(config, args, console=None)

    assert exit_code == EXIT_RISK_GATE_BLOCKED
