from tradey.agents.pipeline import run_pipeline
from tradey.models import QuoteSnapshot, TradingConfig


def _config(max_position: float = 20000.0) -> TradingConfig:
    return TradingConfig(
        watch_symbol="MY.1155",
        max_position_value_rm=max_position,
        max_daily_loss_rm=500.0,
        require_manual_approval_live=True,
        lot_size=100,
        quote_timeout_seconds=8.0,
    )


def _quote(last_price: float = 10.0) -> QuoteSnapshot:
    return QuoteSnapshot(
        symbol="MY.1155",
        last_price=last_price,
        open_price=9.8,
        high_price=10.2,
        low_price=9.7,
        prev_close_price=9.9,
    )


def test_pipeline_produces_signal_and_action() -> None:
    result = run_pipeline(_quote(), _config(), "SIMULATE")
    assert len(result.signals) >= 1
    assert result.final_action in {"BUY", "SELL", "HOLD", "BLOCKED"}


def test_pipeline_blocks_when_position_limit_breached() -> None:
    result = run_pipeline(_quote(last_price=500.0), _config(max_position=10000.0), "SIMULATE")
    assert result.risk_approved is False
    assert result.final_action == "BLOCKED"


def test_pipeline_blocks_on_non_positive_prices() -> None:
    result = run_pipeline(_quote(last_price=0.0), _config(), "SIMULATE")
    assert result.risk_approved is False
    assert result.final_action == "BLOCKED"
