from __future__ import annotations

from dataclasses import asdict
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
from typing import Any

from tradey.models import AccountSnapshot, MoomooConfig, PositionSnapshot


class AccountConnectorError(RuntimeError):
    pass


def _call_with_timeout(callable_obj, timeout_seconds: float):
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(callable_obj)
        try:
            return future.result(timeout=timeout_seconds)
        except FutureTimeoutError as exc:
            raise AccountConnectorError(
                f"Account query timed out after {timeout_seconds}s"
            ) from exc
        except Exception as exc:  # pragma: no cover
            raise AccountConnectorError("Account query thread failed") from exc


def _first_present(row: dict[str, Any], keys: list[str]) -> Any:
    for key in keys:
        value = row.get(key)
        if value not in (None, ""):
            return value
    return None


def _to_float(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def fetch_account_snapshot(
    config: MoomooConfig,
    trade_env: str,
    timeout_seconds: float,
) -> tuple[AccountSnapshot | None, list[PositionSnapshot]]:
    """Fetch account summary and positions from OpenD trade context."""
    try:
        from moomoo import Currency, OpenSecTradeContext, RET_OK, TrdMarket
    except (ImportError, ModuleNotFoundError) as exc:  # pragma: no cover
        raise AccountConnectorError(
            "moomoo-api is not installed. Install dependencies first."
        ) from exc

    trade_ctx = OpenSecTradeContext(
        filter_trdmarket=TrdMarket.MY,
        host=config.host,
        port=config.port,
        security_firm=config.security_firm,
    )

    try:
        acc_ret, acc_df = _call_with_timeout(trade_ctx.get_acc_list, timeout_seconds)
        if acc_ret != RET_OK:
            raise AccountConnectorError(f"Account list query failed: {acc_df}")
        if acc_df.empty:
            return None, []

        acc_row = acc_df.iloc[0].to_dict()
        acc_id = int(_first_present(acc_row, ["acc_id"]) or 0)
        acc_index = int(_first_present(acc_row, ["acc_index"]) or 0)

        info_ret, info_df = _call_with_timeout(
            lambda: trade_ctx.accinfo_query(
                trd_env=trade_env,
                acc_id=acc_id,
                acc_index=acc_index,
                currency=Currency.MYR,
            ),
            timeout_seconds,
        )
        if info_ret != RET_OK:
            raise AccountConnectorError(f"Account info query failed: {info_df}")

        account_snapshot: AccountSnapshot | None = None
        if not info_df.empty:
            info_row = info_df.iloc[0].to_dict()
            account_snapshot = AccountSnapshot(
                account_id=str(_first_present(info_row, ["acc_id", "acc_id_str"]) or acc_id),
                currency=str(_first_present(info_row, ["currency"]) or "MYR"),
                total_assets=_to_float(
                    _first_present(
                        info_row,
                        ["total_assets", "total_assets_val", "total_assets_value", "power"],
                    )
                ),
                cash=_to_float(
                    _first_present(
                        info_row,
                        ["cash", "cash_bal", "cash_balance", "avl_withdrawal_cash"],
                    )
                ),
                market_value=_to_float(
                    _first_present(
                        info_row,
                        ["market_val", "market_value", "securities_assets"],
                    )
                ),
            )

        position_ret, position_df = _call_with_timeout(
            lambda: trade_ctx.position_list_query(
                trd_env=trade_env,
                acc_id=acc_id,
                acc_index=acc_index,
                currency=Currency.MYR,
            ),
            timeout_seconds,
        )
        if position_ret != RET_OK:
            raise AccountConnectorError(f"Position list query failed: {position_df}")

        positions: list[PositionSnapshot] = []
        if not position_df.empty:
            for _, row in position_df.iterrows():
                row_dict = row.to_dict()
                symbol = str(_first_present(row_dict, ["code", "symbol"]) or "")
                if not symbol:
                    continue
                quantity = _to_float(_first_present(row_dict, ["qty", "position_qty", "can_sell_qty"]))
                positions.append(
                    PositionSnapshot(
                        symbol=symbol,
                        quantity=quantity or 0.0,
                        market_value=_to_float(_first_present(row_dict, ["market_val", "market_value"])),
                        unrealized_pl=_to_float(_first_present(row_dict, ["pl_val", "unrealized_pl"])),
                    )
                )

        return account_snapshot, positions
    finally:
        trade_ctx.close()


def account_snapshot_to_log_dict(account_snapshot: AccountSnapshot | None) -> dict[str, Any] | None:
    if account_snapshot is None:
        return None
    return asdict(account_snapshot)


def positions_to_log_dict(positions: list[PositionSnapshot]) -> list[dict[str, Any]]:
    return [asdict(position) for position in positions]


def fetch_broker_order_idempotency_keys(
    config: MoomooConfig,
    trade_env: str,
    timeout_seconds: float,
) -> set[str]:
    """Fetch idempotency keys from broker-side order records.

    Current runtime relies on broker order remarks/client IDs carrying idempotency keys.
    Missing keys are treated as non-reconcilable broker orders and ignored.
    """
    try:
        from moomoo import Currency, OpenSecTradeContext, RET_OK, TrdMarket
    except (ImportError, ModuleNotFoundError) as exc:  # pragma: no cover
        raise AccountConnectorError(
            "moomoo-api is not installed. Install dependencies first."
        ) from exc

    trade_ctx = OpenSecTradeContext(
        filter_trdmarket=TrdMarket.MY,
        host=config.host,
        port=config.port,
        security_firm=config.security_firm,
    )

    try:
        acc_ret, acc_df = _call_with_timeout(trade_ctx.get_acc_list, timeout_seconds)
        if acc_ret != RET_OK:
            raise AccountConnectorError(f"Account list query failed: {acc_df}")
        if acc_df.empty:
            return set()

        acc_row = acc_df.iloc[0].to_dict()
        acc_id = int(_first_present(acc_row, ["acc_id"]) or 0)
        acc_index = int(_first_present(acc_row, ["acc_index"]) or 0)

        orders_ret, orders_df = _call_with_timeout(
            lambda: trade_ctx.order_list_query(
                trd_env=trade_env,
                acc_id=acc_id,
                acc_index=acc_index,
                currency=Currency.MYR,
            ),
            timeout_seconds,
        )
        if orders_ret != RET_OK:
            raise AccountConnectorError(f"Order list query failed: {orders_df}")
        if orders_df.empty:
            return set()

        idempotency_keys: set[str] = set()
        for _, row in orders_df.iterrows():
            row_dict = row.to_dict()
            candidate = _first_present(
                row_dict,
                [
                    "remark",
                    "remark_str",
                    "order_remark",
                    "client_order_id",
                    "cl_order_id",
                    "idempotency_key",
                ],
            )
            if candidate is None:
                continue
            normalized = str(candidate).strip()
            if not normalized:
                continue
            idempotency_keys.add(normalized)

        return idempotency_keys
    finally:
        trade_ctx.close()
