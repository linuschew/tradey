import pytest

from tradey.app import (
    EXIT_BROKER_CONNECTIVITY_ERROR,
    EXIT_QUOTE_CONNECTOR_ERROR,
    _effective_failure_limit,
    _effective_mode,
    _mode_label,
    _retryable_exit_code,
)


def test_effective_mode_uses_config_when_no_cli_override() -> None:
    assert _effective_mode("SIMULATE", None) == "SIMULATE"
    assert _effective_mode("REAL", None) == "REAL"


def test_effective_mode_honors_cli_override() -> None:
    assert _effective_mode("SIMULATE", "live") == "REAL"
    assert _effective_mode("REAL", "simulate") == "SIMULATE"


def test_mode_label_is_explicit() -> None:
    assert _mode_label("SIMULATE") == "SIMULATING (PAPER TRADE)"
    assert _mode_label("REAL") == "LIVE TRADING"


def test_invalid_modes_raise_errors() -> None:
    with pytest.raises(ValueError):
        _effective_mode("BROKEN", None)
    with pytest.raises(ValueError):
        _effective_mode("SIMULATE", "bad")
    with pytest.raises(ValueError):
        _mode_label("BROKEN")


def test_retryable_exit_codes_are_connectivity_only() -> None:
    assert _retryable_exit_code(EXIT_QUOTE_CONNECTOR_ERROR) is True
    assert _retryable_exit_code(EXIT_BROKER_CONNECTIVITY_ERROR) is True
    assert _retryable_exit_code(5) is False
    assert _retryable_exit_code(6) is False


def test_effective_failure_limit_is_stricter_in_real_mode() -> None:
    assert _effective_failure_limit("REAL", 5) == 1
    assert _effective_failure_limit("SIMULATE", 5) == 5
    assert _effective_failure_limit("SIMULATE", 0) == 1
