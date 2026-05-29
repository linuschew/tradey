from tradey.models import QuoteSnapshot, TradingConfig
from tradey.risk.policy import pre_trade_quote_sanity


def _config() -> TradingConfig:
    return TradingConfig(
        watch_symbol="MY.1155",
        max_position_value_rm=20000.0,
        max_daily_loss_rm=500.0,
        require_manual_approval_live=True,
        lot_size=100,
        quote_timeout_seconds=8.0,
    )


def test_rejects_invalid_symbol_format() -> None:
    quote = QuoteSnapshot(
        symbol="MY.11555",
        last_price=10.0,
        open_price=9.8,
        high_price=10.2,
        low_price=9.7,
        prev_close_price=9.9,
    )
    decision = pre_trade_quote_sanity(quote, _config())
    assert decision.allowed is False


def test_rejects_non_positive_price() -> None:
    quote = QuoteSnapshot(
        symbol="MY.1155",
        last_price=0.0,
        open_price=9.8,
        high_price=10.2,
        low_price=9.7,
        prev_close_price=9.9,
    )
    decision = pre_trade_quote_sanity(quote, _config())
    assert decision.allowed is False


def test_rejects_when_lot_value_exceeds_limit() -> None:
    quote = QuoteSnapshot(
        symbol="MY.1155",
        last_price=300.0,
        open_price=295.0,
        high_price=302.0,
        low_price=294.0,
        prev_close_price=296.0,
    )
    decision = pre_trade_quote_sanity(quote, _config())
    assert decision.allowed is False


def test_accepts_valid_quote() -> None:
    quote = QuoteSnapshot(
        symbol="MY.1155",
        last_price=10.0,
        open_price=9.8,
        high_price=10.2,
        low_price=9.7,
        prev_close_price=9.9,
    )
    decision = pre_trade_quote_sanity(quote, _config())
    assert decision.allowed is True
