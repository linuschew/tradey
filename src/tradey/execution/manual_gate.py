import logging

from tradey.models import MoomooConfig, TradingConfig


logger = logging.getLogger(__name__)


def require_human_approval(moomoo: MoomooConfig, trading: TradingConfig) -> bool:
    if moomoo.trade_env == "SIMULATE":
        logger.info("SIMULATE mode: manual live approval is bypassed")
        return False
    logger.info(
        "REAL mode: manual live approval is %s",
        "enabled" if trading.require_manual_approval_live else "disabled",
    )
    return trading.require_manual_approval_live
