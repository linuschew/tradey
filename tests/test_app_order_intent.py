from types import SimpleNamespace

from tradey import app as app_module
from tradey.agents.schemas import AgentSignal, PipelineOutput
from tradey.models import AppConfig, MoomooConfig, OrderIntent, QuoteSnapshot, RiskDecision, TradingConfig


def _config() -> AppConfig:
    return AppConfig(
        moomoo=MoomooConfig(
            host="127.0.0.1",
            port=11111,
            trade_env="SIMULATE",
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
    return SimpleNamespace(demo=True, dashboard=False, account_panel=False)


def _quote() -> QuoteSnapshot:
    return QuoteSnapshot(
        symbol="MY.1155",
        last_price=10.0,
        open_price=9.8,
        high_price=10.2,
        low_price=9.7,
        prev_close_price=9.9,
    )


def _pipeline(action: str = "BUY") -> PipelineOutput:
    return PipelineOutput(
        signals=[
            AgentSignal(
                agent_name="technical",
                direction="BUY",
                confidence=0.7,
                reasoning="Momentum positive",
                timestamp="2026-05-29T00:00:00+00:00",
            )
        ],
        risk_approved=True,
        risk_reasoning="Risk constraints satisfied.",
        final_action=action,
    )


def test_run_cycle_records_created_then_duplicate_order_intent(monkeypatch) -> None:
    events = []

    monkeypatch.setattr(app_module, "_ORDER_INTENT_KEYS_CACHE", set())
    monkeypatch.setattr(app_module, "_demo_snapshot", lambda *_: _quote())
    monkeypatch.setattr(app_module, "pre_trade_quote_sanity", lambda *_: RiskDecision(True, "ok"))
    monkeypatch.setattr(app_module, "run_pipeline", lambda *_: _pipeline(action="BUY"))
    monkeypatch.setattr(app_module, "require_human_approval", lambda *_: False)
    monkeypatch.setattr(app_module, "_append_event", lambda name, payload: events.append((name, payload)))

    first_exit = app_module._run_cycle(_config(), _args(), console=None)
    second_exit = app_module._run_cycle(_config(), _args(), console=None)

    assert first_exit == app_module.EXIT_SUCCESS
    assert second_exit == app_module.EXIT_SUCCESS

    order_events = [name for name, _payload in events if name.startswith("order_intent_")]
    assert "order_intent_created" in order_events
    assert "order_intent_duplicate_ignored" in order_events

    ack_events = [payload for name, payload in events if name == "execution_acknowledgement"]
    assert len(ack_events) == 1
    assert ack_events[0]["idempotency_key"]
    assert ack_events[0]["state"] == "SIMULATE_ACCEPTED"


def test_run_cycle_does_not_create_order_intent_for_hold(monkeypatch) -> None:
    events = []

    monkeypatch.setattr(app_module, "_ORDER_INTENT_KEYS_CACHE", set())
    monkeypatch.setattr(app_module, "_demo_snapshot", lambda *_: _quote())
    monkeypatch.setattr(app_module, "pre_trade_quote_sanity", lambda *_: RiskDecision(True, "ok"))
    monkeypatch.setattr(app_module, "run_pipeline", lambda *_: _pipeline(action="HOLD"))
    monkeypatch.setattr(app_module, "require_human_approval", lambda *_: False)
    monkeypatch.setattr(app_module, "_append_event", lambda name, payload: events.append((name, payload)))

    exit_code = app_module._run_cycle(_config(), _args(), console=None)

    assert exit_code == app_module.EXIT_SUCCESS
    assert not any(name.startswith("order_intent_") for name, _payload in events)
    assert not any(name == "execution_acknowledgement" for name, _payload in events)


def test_run_cycle_marks_account_panel_skipped_in_demo(monkeypatch) -> None:
    events = []
    args = _args()
    args.account_panel = True

    monkeypatch.setattr(app_module, "_ORDER_INTENT_KEYS_CACHE", set())
    monkeypatch.setattr(app_module, "_demo_snapshot", lambda *_: _quote())
    monkeypatch.setattr(app_module, "pre_trade_quote_sanity", lambda *_: RiskDecision(True, "ok"))
    monkeypatch.setattr(app_module, "run_pipeline", lambda *_: _pipeline(action="HOLD"))
    monkeypatch.setattr(app_module, "require_human_approval", lambda *_: False)
    monkeypatch.setattr(app_module, "_append_event", lambda name, payload: events.append((name, payload)))

    exit_code = app_module._run_cycle(_config(), args, console=None)

    assert exit_code == app_module.EXIT_SUCCESS
    assert any(name == "account_snapshot_skipped" for name, _payload in events)


def test_run_cycle_records_live_pending_manual_ack(monkeypatch) -> None:
    events = []
    config = _config()
    config = AppConfig(
        moomoo=MoomooConfig(
            host=config.moomoo.host,
            port=config.moomoo.port,
            trade_env="REAL",
            security_firm=config.moomoo.security_firm,
            trade_password_plain=config.moomoo.trade_password_plain,
        ),
        trading=config.trading,
    )

    monkeypatch.setattr(app_module, "_ORDER_INTENT_KEYS_CACHE", set())
    monkeypatch.setattr(app_module, "_demo_snapshot", lambda *_: _quote())
    monkeypatch.setattr(app_module, "pre_trade_quote_sanity", lambda *_: RiskDecision(True, "ok"))
    monkeypatch.setattr(app_module, "run_pipeline", lambda *_: _pipeline(action="BUY"))
    monkeypatch.setattr(app_module, "require_human_approval", lambda *_: True)
    monkeypatch.setattr(app_module, "_append_event", lambda name, payload: events.append((name, payload)))

    exit_code = app_module._run_cycle(config, _args(), console=None)

    assert exit_code == app_module.EXIT_SUCCESS
    ack_payloads = [payload for name, payload in events if name == "execution_acknowledgement"]
    assert len(ack_payloads) == 1
    assert ack_payloads[0]["state"] == "LIVE_PENDING_MANUAL_APPROVAL"


def test_run_cycle_emits_broker_reconciliation_for_live_auto_approved(monkeypatch) -> None:
    events = []
    config = _config()
    config = AppConfig(
        moomoo=MoomooConfig(
            host=config.moomoo.host,
            port=config.moomoo.port,
            trade_env="REAL",
            security_firm=config.moomoo.security_firm,
            trade_password_plain=config.moomoo.trade_password_plain,
        ),
        trading=TradingConfig(
            watch_symbol=config.trading.watch_symbol,
            max_position_value_rm=config.trading.max_position_value_rm,
            max_daily_loss_rm=config.trading.max_daily_loss_rm,
            require_manual_approval_live=False,
            lot_size=config.trading.lot_size,
            quote_timeout_seconds=config.trading.quote_timeout_seconds,
        ),
    )
    args = _args()
    args.demo = False

    monkeypatch.setattr(app_module, "_ORDER_INTENT_KEYS_CACHE", set())
    monkeypatch.setattr(app_module, "fetch_live_quote", lambda *_args, **_kwargs: _quote())
    monkeypatch.setattr(app_module, "pre_trade_quote_sanity", lambda *_: RiskDecision(True, "ok"))
    monkeypatch.setattr(app_module, "run_pipeline", lambda *_: _pipeline(action="BUY"))
    monkeypatch.setattr(app_module, "require_human_approval", lambda *_: False)
    monkeypatch.setattr(app_module, "_pending_broker_intents_from_ledger", lambda: ())
    monkeypatch.setattr(app_module, "fetch_broker_order_idempotency_keys", lambda *_args, **_kwargs: set())
    monkeypatch.setattr(app_module, "_append_event", lambda name, payload: events.append((name, payload)))

    exit_code = app_module._run_cycle(config, args, console=None)

    assert exit_code == app_module.EXIT_SUCCESS
    reconciliation_payloads = [payload for name, payload in events if name == "broker_reconciliation"]
    assert len(reconciliation_payloads) == 1
    assert reconciliation_payloads[0]["mode"] == "REAL"
    assert reconciliation_payloads[0]["pending_count"] == 1
    assert reconciliation_payloads[0]["matched_count"] == 0


def test_rotate_ledger_preserves_order_intent_cache(tmp_path, monkeypatch) -> None:
    ledger_path = tmp_path / "event_ledger.jsonl"
    ledger_path.write_text("x" * 128, encoding="utf-8")

    monkeypatch.setattr(app_module, "_ORDER_INTENT_KEYS_CACHE", {"known-key"})

    app_module._rotate_ledger_if_needed(ledger_path, max_size_bytes=1)

    assert app_module._ORDER_INTENT_KEYS_CACHE == {"known-key"}
    assert not ledger_path.exists()


def test_record_order_intent_does_not_mutate_cache_when_write_fails(monkeypatch) -> None:
    cache = set()
    monkeypatch.setattr(app_module, "_ORDER_INTENT_KEYS_CACHE", cache)

    intent = OrderIntent(
        idempotency_key="failing-key",
        created_at_utc="2026-05-29T00:00:00+00:00",
        mode="SIMULATE",
        symbol="MY.1155",
        side="BUY",
        quantity=100,
        reference_price=10.0,
        risk_reasoning="ok",
        signal_summary="technical:BUY:0.70",
    )

    def _failing_append(name, payload):
        if name == "order_intent_created":
            raise RuntimeError("disk full")

    monkeypatch.setattr(app_module, "_append_event", _failing_append)

    try:
        app_module._record_order_intent(intent)
    except RuntimeError:
        pass

    assert "failing-key" not in cache
