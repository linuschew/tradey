from tradey.execution.manual_gate import require_human_approval
from tradey.models import MoomooConfig, TradingConfig


def _trading(require_approval: bool) -> TradingConfig:
    return TradingConfig(
        watch_symbol="MY.1155",
        max_position_value_rm=20000.0,
        max_daily_loss_rm=500.0,
        require_manual_approval_live=require_approval,
        lot_size=100,
        quote_timeout_seconds=8.0,
    )


def test_simulate_mode_always_bypasses_manual_approval() -> None:
    moomoo = MoomooConfig(
        host="127.0.0.1",
        port=11111,
        trade_env="SIMULATE",
        security_firm="FUTUSG",
        trade_password_plain="x",
    )
    assert require_human_approval(moomoo, _trading(True)) is False


def test_real_mode_respects_manual_approval_flag() -> None:
    moomoo = MoomooConfig(
        host="127.0.0.1",
        port=11111,
        trade_env="REAL",
        security_firm="FUTUSG",
        trade_password_plain="x",
    )
    assert require_human_approval(moomoo, _trading(True)) is True
    assert require_human_approval(moomoo, _trading(False)) is False
