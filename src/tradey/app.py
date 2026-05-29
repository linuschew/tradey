from __future__ import annotations

import argparse
from collections import deque
import json
import logging
from dataclasses import replace
from pathlib import Path
from datetime import datetime, timezone
from threading import RLock
import time

from tradey.agents.pipeline import run_pipeline
from tradey.config import ConfigError, load_app_config
from tradey.connectors.moomoo_account import (
    AccountConnectorError,
    account_snapshot_to_log_dict,
    fetch_broker_order_idempotency_keys,
    fetch_account_snapshot,
    positions_to_log_dict,
)
from tradey.connectors.moomoo_quote import (
    QuoteConnectorError,
    check_opend_reachable,
    fetch_live_quote,
    to_log_dict,
)
from tradey.dashboard import render_operator_dashboard
from tradey.execution.acknowledgement import (
    STATE_LIVE_AUTO_APPROVED_PENDING_BROKER,
    build_execution_acknowledgement,
    to_log_dict as execution_ack_to_log_dict,
)
from tradey.execution.ledger_replay import load_events_from_jsonl, validate_order_intent_ledger
from tradey.execution.manual_gate import require_human_approval
from tradey.execution.order_intent import build_order_intent, to_log_dict as order_intent_to_log_dict
from tradey.execution.reconciliation import (
    PendingBrokerIntent,
    include_pending_intent,
    load_pending_broker_intents,
    reconcile_pending_broker_intents,
    to_log_dict as broker_reconciliation_to_log_dict,
)
from tradey.models import OrderIntent, QuoteSnapshot
from tradey.operator_state import build_operator_dashboard_state
from tradey.risk.policy import pre_trade_quote_sanity
from rich.console import Console


logger = logging.getLogger("tradey")

EXIT_SUCCESS = 0
EXIT_CONFIG_ERROR = 2
EXIT_QUOTE_CONNECTOR_ERROR = 3
EXIT_BROKER_CONNECTIVITY_ERROR = 4
EXIT_RISK_GATE_BLOCKED = 5
EXIT_MODE_VALIDATION_ERROR = 6
EXIT_WATCH_FAILURE_LIMIT = 7
EXIT_LEDGER_VALIDATION_FAILED = 8

_ORDER_INTENT_KEYS_CACHE: set[str] | None = None
_ORDER_INTENT_KEYS_LOCK = RLock()
_CRITICAL_AUDIT_EVENTS = {
    "order_intent_created",
    "order_intent_duplicate_ignored",
    "execution_acknowledgement",
    "broker_reconciliation",
}


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Tradey live-data bootstrap")
    parser.add_argument(
        "--mode",
        choices=["simulate", "live"],
        help="Override mode from config: simulate=paper trade, live=real mode",
    )
    parser.add_argument(
        "--dashboard",
        action="store_true",
        help="Render terminal dashboard with quote, signals, and risk status",
    )
    parser.add_argument(
        "--account-panel",
        action="store_true",
        help="Load and render account and positions panel (requires OpenD trade connectivity)",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Use local sample quote so the app runs without OpenD",
    )
    parser.add_argument(
        "--watch",
        action="store_true",
        help="Keep dashboard running and refresh continuously until Ctrl+C",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=2.0,
        help="Refresh interval in seconds when --watch is enabled",
    )
    parser.add_argument(
        "--max-consecutive-failures",
        type=int,
        default=5,
        help="Max consecutive connectivity failures before watch loop exits",
    )
    parser.add_argument(
        "--heartbeat-seconds",
        type=float,
        default=15.0,
        help="OpenD reachability check interval when --watch is enabled",
    )
    parser.add_argument(
        "--max-cycles",
        type=int,
        default=0,
        help="Optional max watch cycles to run (0 means unlimited)",
    )
    parser.add_argument(
        "--validate-ledger",
        action="store_true",
        help="Validate runtime order-intent ledger consistency and exit",
    )
    parser.add_argument(
        "--reconciliation-grace-seconds",
        type=float,
        default=180.0,
        help="Grace window before unmatched broker-pending intents are considered stale",
    )
    return parser.parse_args()


def _retryable_exit_code(exit_code: int) -> bool:
    return exit_code in {EXIT_QUOTE_CONNECTOR_ERROR, EXIT_BROKER_CONNECTIVITY_ERROR}


def _effective_failure_limit(mode: str, configured_limit: int) -> int:
    if mode == "REAL":
        return 1
    return max(1, configured_limit)


def _effective_mode(config_mode: str, cli_mode: str | None) -> str:
    if config_mode not in {"SIMULATE", "REAL"}:
        raise ValueError(f"Invalid config mode: {config_mode}")
    if cli_mode is None:
        effective_mode = config_mode
    elif cli_mode == "simulate":
        effective_mode = "SIMULATE"
    elif cli_mode == "live":
        effective_mode = "REAL"
    else:
        raise ValueError(f"Invalid CLI mode: {cli_mode}")

    if effective_mode not in {"SIMULATE", "REAL"}:
        raise ValueError(f"Invalid effective mode: {effective_mode}")
    return effective_mode


def _mode_label(mode: str) -> str:
    if mode == "SIMULATE":
        return "SIMULATING (PAPER TRADE)"
    if mode == "REAL":
        return "LIVE TRADING"
    raise ValueError(f"Invalid mode label request: {mode}")


def _ensure_runtime_dir() -> Path:
    runtime_dir = Path("runtime")
    runtime_dir.mkdir(parents=True, exist_ok=True)
    return runtime_dir


def _rotate_ledger_if_needed(path: Path, max_size_bytes: int = 5 * 1024 * 1024) -> None:
    if not path.exists():
        return
    if path.stat().st_size <= max_size_bytes:
        return

    suffix = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    archived = path.with_name(f"{path.stem}.{suffix}{path.suffix}")
    path.rename(archived)


def _append_event(event_name: str, payload: dict) -> None:
    runtime_dir = _ensure_runtime_dir()
    ledger_path = runtime_dir / "event_ledger.jsonl"
    _rotate_ledger_if_needed(ledger_path)

    event = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "event": event_name,
        "payload": payload,
    }
    try:
        with ledger_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(event) + "\n")
    except OSError as exc:
        if event_name in _CRITICAL_AUDIT_EVENTS:
            logger.error("Critical audit event write failed for '%s': %s", event_name, exc)
            raise RuntimeError(f"Critical audit write failed for {event_name}") from exc
        logger.warning("Failed to append event '%s': %s", event_name, exc)


def _read_recent_events(limit: int = 5) -> list[dict]:
    ledger_path = _ensure_runtime_dir() / "event_ledger.jsonl"
    if not ledger_path.exists():
        return []

    events: deque[dict] = deque(maxlen=limit)
    with ledger_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                parsed = json.loads(line)
            except json.JSONDecodeError as exc:
                logger.warning("Skipping malformed event ledger entry: %s", exc)
                continue
            if isinstance(parsed, dict):
                events.append(parsed)
    return list(events)


def _order_intent_keys() -> set[str]:
    global _ORDER_INTENT_KEYS_CACHE
    with _ORDER_INTENT_KEYS_LOCK:
        if _ORDER_INTENT_KEYS_CACHE is not None:
            return set(_ORDER_INTENT_KEYS_CACHE)

        keys: set[str] = set()
        ledger_path = _ensure_runtime_dir() / "event_ledger.jsonl"
        if ledger_path.exists():
            with ledger_path.open("r", encoding="utf-8") as handle:
                for line in handle:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        parsed = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if not isinstance(parsed, dict):
                        continue
                    event_name = parsed.get("event")
                    if event_name not in {"order_intent_created", "order_intent_duplicate_ignored"}:
                        continue
                    payload = parsed.get("payload")
                    if not isinstance(payload, dict):
                        continue
                    key = payload.get("idempotency_key")
                    if isinstance(key, str) and key:
                        keys.add(key)

        _ORDER_INTENT_KEYS_CACHE = keys
        return set(_ORDER_INTENT_KEYS_CACHE)


def _record_order_intent(order_intent: OrderIntent) -> str:
    global _ORDER_INTENT_KEYS_CACHE
    event_payload = {**order_intent_to_log_dict(order_intent), "event_version": 2}
    with _ORDER_INTENT_KEYS_LOCK:
        seen_keys = _order_intent_keys()
        if order_intent.idempotency_key in seen_keys:
            _append_event("order_intent_duplicate_ignored", event_payload)
            return "order_intent_duplicate_ignored"

        _append_event("order_intent_created", event_payload)
        _ORDER_INTENT_KEYS_CACHE = seen_keys | {order_intent.idempotency_key}
        return "order_intent_created"


def _pending_broker_intents_from_ledger() -> tuple[PendingBrokerIntent, ...]:
    ledger_path = _ensure_runtime_dir() / "event_ledger.jsonl"
    events = load_events_from_jsonl(ledger_path)
    return load_pending_broker_intents(events)


def _run_broker_reconciliation(
    config,
    mode: str,
    *,
    pending_intents: tuple[PendingBrokerIntent, ...],
    grace_seconds: float,
) -> None:
    if mode != "REAL":
        return
    if not pending_intents:
        return

    try:
        broker_keys = fetch_broker_order_idempotency_keys(
            config.moomoo,
            trade_env=mode,
            timeout_seconds=config.trading.quote_timeout_seconds,
        )
    except AccountConnectorError as exc:
        logger.warning("Broker reconciliation query failed: %s", exc)
        _append_event(
            "broker_reconciliation_error",
            {
                "mode": mode,
                "reason": str(exc),
                "pending_count": len(pending_intents),
            },
        )
        return

    report = reconcile_pending_broker_intents(
        pending_intents,
        broker_keys,
        mode=mode,
        grace_seconds=grace_seconds,
    )
    _append_event("broker_reconciliation", broker_reconciliation_to_log_dict(report))

    if report.stale_missing_count > 0:
        logger.error(
            "Broker reconciliation detected stale unmatched intents: %s",
            report.stale_missing_keys,
        )


def _demo_snapshot(symbol: str) -> QuoteSnapshot:
    second = datetime.now(timezone.utc).second
    wobble = (second % 7) * 0.01
    last_price = 10.10 + wobble
    return QuoteSnapshot(
        symbol=symbol,
        last_price=last_price,
        open_price=9.95,
        high_price=max(10.25, last_price + 0.05),
        low_price=9.90,
        prev_close_price=9.98,
    )


def _run_cycle(config, args: argparse.Namespace, console: Console | None) -> int:
    mode = config.moomoo.trade_env
    account_snapshot = None
    positions = []

    if args.demo:
        snapshot = _demo_snapshot(config.trading.watch_symbol)
    else:
        try:
            snapshot = fetch_live_quote(
                config.moomoo,
                config.trading.watch_symbol,
                timeout_seconds=config.trading.quote_timeout_seconds,
            )
        except QuoteConnectorError as exc:
            logger.error("Live quote fetch failed: %s", exc)
            return EXIT_QUOTE_CONNECTOR_ERROR
        except (ConnectionError, TimeoutError, OSError, ValueError) as exc:
            logger.exception("Unexpected broker connectivity failure: %s", exc)
            return EXIT_BROKER_CONNECTIVITY_ERROR

    if args.account_panel:
        if args.demo:
            _append_event(
                "account_snapshot_skipped",
                {"reason": "demo_mode", "mode": mode},
            )
        else:
            try:
                account_snapshot, positions = fetch_account_snapshot(
                    config.moomoo,
                    trade_env=mode,
                    timeout_seconds=config.trading.quote_timeout_seconds,
                )
                _append_event(
                    "account_snapshot",
                    {
                        "account": account_snapshot_to_log_dict(account_snapshot),
                        "positions": positions_to_log_dict(positions),
                    },
                )
            except AccountConnectorError as exc:
                logger.warning("Account panel load failed: %s", exc)
                _append_event(
                    "account_snapshot_error",
                    {"reason": str(exc), "mode": mode},
                )

    _append_event("quote_snapshot", to_log_dict(snapshot))
    risk_decision = pre_trade_quote_sanity(snapshot, config.trading)
    _append_event("risk_decision", {"allowed": risk_decision.allowed, "reason": risk_decision.reason})

    pipeline_output = run_pipeline(snapshot, config.trading, config.moomoo.trade_env)
    _append_event(
        "agent_pipeline",
        {
            "risk_approved": pipeline_output.risk_approved,
            "risk_reasoning": pipeline_output.risk_reasoning,
            "final_action": pipeline_output.final_action,
            "signals": [signal.model_dump() for signal in pipeline_output.signals],
        },
    )

    order_intent = build_order_intent(
        snapshot,
        pipeline_output,
        config.trading,
        mode,
    )
    order_intent_event_name: str | None = None
    execution_ack = None
    if order_intent is not None:
        order_intent_event_name = _record_order_intent(order_intent)
        if order_intent_event_name == "order_intent_created":
            logger.info(
                "Order intent created: %s %s qty=%d key=%s",
                order_intent.side,
                order_intent.symbol,
                order_intent.quantity,
                order_intent.idempotency_key,
            )
        else:
            logger.info(
                "Order intent duplicate ignored: key=%s",
                order_intent.idempotency_key,
            )

    logger.info(
        "Quote %s | last=%.4f open=%.4f high=%.4f low=%.4f prev_close=%.4f",
        snapshot.symbol,
        snapshot.last_price,
        snapshot.open_price,
        snapshot.high_price,
        snapshot.low_price,
        snapshot.prev_close_price,
    )
    logger.info(
        "Pipeline action=%s risk_approved=%s signals=%d",
        pipeline_output.final_action,
        pipeline_output.risk_approved,
        len(pipeline_output.signals),
    )

    if args.dashboard:
        if console is not None:
            console.clear()
        state = build_operator_dashboard_state(
            mode=mode,
            quote=snapshot,
            pipeline_output=pipeline_output,
            recent_events=_read_recent_events(limit=5),
            account_snapshot=account_snapshot,
            positions=positions,
            order_intent=order_intent,
        )
        render_operator_dashboard(state, console=console)

    if not risk_decision.allowed:
        logger.warning("Risk gate blocked downstream execution: %s", risk_decision.reason)
        return EXIT_RISK_GATE_BLOCKED

    manual_approval_required = require_human_approval(config.moomoo, config.trading)
    if order_intent is not None and order_intent_event_name == "order_intent_created":
        execution_ack = build_execution_acknowledgement(
            order_intent,
            mode,
            manual_approval_required=manual_approval_required,
        )
        if execution_ack is not None:
            _append_event("execution_acknowledgement", execution_ack_to_log_dict(execution_ack))

    if manual_approval_required:
        logger.warning(
            "REAL mode detected with manual approval required. No order will be placed without operator approval."
        )

    if mode == "REAL" and not args.demo:
        pending_intents = _pending_broker_intents_from_ledger()
        if (
            execution_ack is not None
            and execution_ack.state == STATE_LIVE_AUTO_APPROVED_PENDING_BROKER
        ):
            pending_intents = include_pending_intent(
                pending_intents,
                idempotency_key=execution_ack.idempotency_key,
                acknowledged_at_utc=execution_ack.acknowledged_at_utc,
            )

        _run_broker_reconciliation(
            config,
            mode,
            pending_intents=pending_intents,
            grace_seconds=max(0.0, getattr(args, "reconciliation_grace_seconds", 180.0)),
        )

    return EXIT_SUCCESS


def _run_watch_mode(config, args: argparse.Namespace, console: Console | None, max_cycles: int | None = None) -> int:
    logger.info("Watch mode enabled. Refresh interval: %.2fs", args.interval)
    failure_limit = _effective_failure_limit(
        config.moomoo.trade_env,
        args.max_consecutive_failures,
    )
    heartbeat_interval = max(args.heartbeat_seconds, 1.0)
    consecutive_failures = 0
    last_heartbeat_ts = 0.0
    completed_cycles = 0

    while True:
        if max_cycles is not None and completed_cycles >= max_cycles:
            return EXIT_SUCCESS

        now = time.time()
        if not args.demo and now - last_heartbeat_ts >= heartbeat_interval:
            last_heartbeat_ts = now
            opend_reachable = check_opend_reachable(
                config.moomoo,
                timeout_seconds=min(config.trading.quote_timeout_seconds, heartbeat_interval),
            )
            if not opend_reachable:
                _append_event(
                    "connectivity_warning",
                    {
                        "reason": "heartbeat_failed",
                        "mode": config.moomoo.trade_env,
                        "consecutive_failures": consecutive_failures,
                        "advisory_only": True,
                    },
                )
                logger.warning(
                    "OpenD heartbeat failed (advisory); retry counter is driven by quote cycle failures"
                )

        exit_code = _run_cycle(config, args, console)
        if exit_code == EXIT_SUCCESS:
            if consecutive_failures > 0:
                _append_event(
                    "connectivity_restored",
                    {
                        "mode": config.moomoo.trade_env,
                        "failures_absorbed": consecutive_failures,
                    },
                )
                logger.info("Connectivity restored after %d failure(s)", consecutive_failures)
            consecutive_failures = 0
            completed_cycles += 1
            time.sleep(max(args.interval, 0.2))
            continue

        if not _retryable_exit_code(exit_code):
            return exit_code

        consecutive_failures += 1
        _append_event(
            "connectivity_reconnecting",
            {
                "reason": "quote_cycle_failed",
                "mode": config.moomoo.trade_env,
                "exit_code": exit_code,
                "attempt": consecutive_failures,
                "max_attempts": failure_limit,
            },
        )

        if consecutive_failures >= failure_limit:
            _append_event(
                "connectivity_lost",
                {
                    "mode": config.moomoo.trade_env,
                    "exit_code": exit_code,
                    "failures": consecutive_failures,
                },
            )
            logger.error(
                "Connectivity failure threshold reached (%d/%d); exiting watch mode",
                consecutive_failures,
                failure_limit,
            )
            return EXIT_WATCH_FAILURE_LIMIT

        backoff_seconds = min(max(args.interval, 0.2) * (2 ** (consecutive_failures - 1)), 30.0)
        logger.warning(
            "Recoverable connectivity failure %d/%d; retrying in %.2fs",
            consecutive_failures,
            failure_limit,
            backoff_seconds,
        )
        time.sleep(backoff_seconds)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = _parse_args()

    if args.validate_ledger:
        ledger_path = _ensure_runtime_dir() / "event_ledger.jsonl"
        report = validate_order_intent_ledger(ledger_path)
        logger.info(
            "Ledger replay report: created=%d duplicates=%d acks=%d unique=%d orphan_duplicates=%d unacknowledged=%d pending_reconciliation=%d stale_reconciliation=%d",
            report.created_count,
            report.duplicate_ignored_count,
            report.acknowledgement_count,
            report.unique_keys,
            report.orphan_duplicate_count,
            report.unacknowledged_created_count,
            report.pending_broker_reconciliation_count,
            report.stale_reconciliation_count,
        )
        if (
            report.orphan_duplicate_count > 0
            or report.unacknowledged_created_count > 0
            or report.stale_reconciliation_count > 0
        ):
            logger.error("Ledger replay validation failed: orphan duplicate keys=%s", report.orphan_duplicate_keys)
            logger.error(
                "Ledger replay validation failed: unacknowledged created keys=%s",
                report.unacknowledged_created_keys,
            )
            logger.error(
                "Ledger replay validation failed: stale reconciliation keys=%s",
                report.stale_reconciliation_keys,
            )
            return EXIT_LEDGER_VALIDATION_FAILED
        return EXIT_SUCCESS

    try:
        config = load_app_config()
    except ConfigError as exc:
        logger.error("Configuration error: %s", exc)
        return EXIT_CONFIG_ERROR

    try:
        effective_mode = _effective_mode(config.moomoo.trade_env, args.mode)
    except ValueError as exc:
        logger.error("Mode validation error: %s", exc)
        return EXIT_MODE_VALIDATION_ERROR

    if args.mode is not None and effective_mode != config.moomoo.trade_env:
        logger.warning(
            "CLI MODE OVERRIDE: config=%s -> effective=%s (--mode=%s)",
            config.moomoo.trade_env,
            effective_mode,
            args.mode,
        )

    config = replace(config, moomoo=replace(config.moomoo, trade_env=effective_mode))

    logger.info("Starting Tradey v0.1 live-data bootstrap")
    logger.warning("RUN MODE: %s", _mode_label(config.moomoo.trade_env))
    logger.info("Symbol: %s", config.trading.watch_symbol)
    _append_event(
        "run_mode",
        {
            "mode": config.moomoo.trade_env,
            "label": _mode_label(config.moomoo.trade_env),
        },
    )

    if args.demo:
        logger.warning("DEMO MODE ACTIVE: using local sample snapshot")

    console = Console() if args.dashboard else None

    if args.watch:
        max_cycles = args.max_cycles if args.max_cycles > 0 else None
        try:
            return _run_watch_mode(config, args, console, max_cycles=max_cycles)
        except KeyboardInterrupt:
            logger.info("Watch mode stopped by user")
            return EXIT_SUCCESS

    exit_code = _run_cycle(config, args, console)
    if exit_code != EXIT_SUCCESS:
        return exit_code

    logger.info("Bootstrap completed: live quote path and deterministic risk gate are working")
    return EXIT_SUCCESS


if __name__ == "__main__":
    raise SystemExit(main())
