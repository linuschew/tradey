import re

from tradey.models import QuoteSnapshot, RiskDecision, TradingConfig


BURSA_SYMBOL_PATTERN = re.compile(r"^MY\.\d{4}$")


def pre_trade_quote_sanity(snapshot: QuoteSnapshot, config: TradingConfig) -> RiskDecision:
    """Apply deterministic pre-trade checks before any order intent is accepted."""
    if not BURSA_SYMBOL_PATTERN.match(snapshot.symbol):
        return RiskDecision(False, "Invalid Bursa symbol format. Expected MY.<4-digit-code>")

    if snapshot.last_price <= 0:
        return RiskDecision(False, "Live quote has non-positive last price")

    implied_position_value = snapshot.last_price * float(config.lot_size)
    if implied_position_value > config.max_position_value_rm:
        return RiskDecision(
            False,
            "Estimated single-lot value exceeds max_position_value_rm",
        )

    return RiskDecision(True, "Quote passed v1 deterministic pre-trade checks")
