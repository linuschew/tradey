from __future__ import annotations

from dataclasses import asdict
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
import socket
from typing import Any

from tradey.models import MoomooConfig, QuoteSnapshot


class QuoteConnectorError(RuntimeError):
    pass


def check_opend_reachable(config: MoomooConfig, timeout_seconds: float = 2.0) -> bool:
    """Return True when OpenD TCP endpoint is reachable within timeout."""
    try:
        with socket.create_connection((config.host, config.port), timeout=timeout_seconds):
            return True
    except OSError:
        return False


def fetch_live_quote(config: MoomooConfig, symbol: str, timeout_seconds: float) -> QuoteSnapshot:
    """Fetch a live quote from OpenD with a bounded request timeout."""
    try:
        from moomoo import OpenQuoteContext, RET_OK
    except (ImportError, ModuleNotFoundError) as exc:  # pragma: no cover
        raise QuoteConnectorError(
            "moomoo-api is not installed. Install dependencies first."
        ) from exc

    quote_ctx = OpenQuoteContext(host=config.host, port=config.port)
    try:
        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(quote_ctx.get_stock_quote, [symbol])
            try:
                ret_code, dataframe = future.result(timeout=timeout_seconds)
            except FutureTimeoutError as exc:
                raise QuoteConnectorError(
                    f"Quote request timed out after {timeout_seconds}s"
                ) from exc
            except Exception as exc:
                raise QuoteConnectorError("Quote request thread failed") from exc

        if ret_code != RET_OK:
            raise QuoteConnectorError(f"Quote request failed: {dataframe}")
        if dataframe.empty:
            raise QuoteConnectorError(f"No quote returned for {symbol}")

        row: dict[str, Any] = dataframe.iloc[0].to_dict()
        return QuoteSnapshot(
            symbol=str(row.get("code", symbol)),
            last_price=float(row.get("last_price", 0.0)),
            open_price=float(row.get("open_price", 0.0)),
            high_price=float(row.get("high_price", 0.0)),
            low_price=float(row.get("low_price", 0.0)),
            prev_close_price=float(row.get("prev_close_price", 0.0)),
        )
    finally:
        quote_ctx.close()


def to_log_dict(snapshot: QuoteSnapshot) -> dict[str, Any]:
    return asdict(snapshot)
