from __future__ import annotations

from pathlib import Path
import stat
import tomllib

from tradey.models import AppConfig, MoomooConfig, TradingConfig


class ConfigError(RuntimeError):
    pass


def _validate_file_permissions(path: Path) -> None:
    mode = path.stat().st_mode
    is_group_or_world_readable = bool(mode & (stat.S_IRGRP | stat.S_IROTH))
    if is_group_or_world_readable:
        raise ConfigError(
            f"Unsafe permission for {path}. Run: chmod 600 {path}"
        )


def load_app_config(config_path: Path | None = None) -> AppConfig:
    """Load and validate application config from local TOML file."""
    path = config_path or Path("config/secrets.local.toml")
    if not path.exists():
        raise ConfigError(
            "Missing config/secrets.local.toml. Copy from config/secrets.local.toml.example"
        )

    _validate_file_permissions(path)

    with path.open("rb") as handle:
        data = tomllib.load(handle)

    moomoo_data = data.get("moomoo", {})
    trading_data = data.get("trading", {})

    required_moomoo = [
        "host",
        "port",
        "trade_env",
        "security_firm",
        "trade_password_plain",
    ]
    for key in required_moomoo:
        if not moomoo_data.get(key):
            raise ConfigError(f"Missing moomoo.{key}")

    required_trading = [
        "watch_symbol",
        "max_position_value_rm",
        "max_daily_loss_rm",
        "require_manual_approval_live",
        "lot_size",
        "quote_timeout_seconds",
    ]
    for key in required_trading:
        if key not in trading_data:
            raise ConfigError(f"Missing trading.{key}")

    moomoo_cfg = MoomooConfig(
        host=str(moomoo_data["host"]),
        port=int(moomoo_data["port"]),
        trade_env=str(moomoo_data["trade_env"]).upper(),
        security_firm=str(moomoo_data["security_firm"]),
        trade_password_plain=str(moomoo_data["trade_password_plain"]),
    )
    if moomoo_cfg.trade_env not in {"SIMULATE", "REAL"}:
        raise ConfigError("moomoo.trade_env must be SIMULATE or REAL")

    trading_cfg = TradingConfig(
        watch_symbol=str(trading_data["watch_symbol"]),
        max_position_value_rm=float(trading_data["max_position_value_rm"]),
        max_daily_loss_rm=float(trading_data["max_daily_loss_rm"]),
        require_manual_approval_live=bool(trading_data["require_manual_approval_live"]),
        lot_size=int(trading_data["lot_size"]),
        quote_timeout_seconds=float(trading_data["quote_timeout_seconds"]),
    )

    if trading_cfg.max_position_value_rm <= 0:
        raise ConfigError("trading.max_position_value_rm must be positive")
    if trading_cfg.max_daily_loss_rm <= 0:
        raise ConfigError("trading.max_daily_loss_rm must be positive")
    if trading_cfg.lot_size <= 0:
        raise ConfigError("trading.lot_size must be a positive integer")
    if trading_cfg.quote_timeout_seconds <= 0:
        raise ConfigError("trading.quote_timeout_seconds must be positive")

    return AppConfig(moomoo=moomoo_cfg, trading=trading_cfg)
